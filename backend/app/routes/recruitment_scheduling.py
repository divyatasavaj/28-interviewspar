"""Read-only scheduling assistance; saving still uses transactional assignment."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.recruitment.core import get_record, key, now, require_booking_staff, role_for_booking
from app.recruitment.interviews import OCCUPIED, approved_professional
from app.recruitment.allocation_booking import booking_allocation
from app.recruitment.scheduling import CONFIRMED_STATES, SLOT_HORIZON, calendar_document, suggested_slots
from app.routes.auth import require_user
from app.routes.recruitment import recruitment_db

router = APIRouter(prefix="/recruitment", tags=["recruitment scheduling"])


@router.get("/bookings/{booking_id}/slots")
def slots(booking_id: str, response: Response, allocation_id: str = Query(min_length=1, max_length=128),
          duration_minutes: int = Query(default=30, ge=10, le=120),
          db=Depends(recruitment_db), user=Depends(require_user)):
    response.headers["Cache-Control"] = "no-store"
    booking = get_record(db, "recruitment_bookings", booking_id)
    require_booking_staff(db, booking, user)
    if booking["status"] not in {"awaiting_assignment", "offered", "declined", "scheduled"}:
        raise HTTPException(409, "This interview cannot be assigned or rescheduled in its current state.")
    allocation = booking_allocation(db, booking, allocation_id)
    interviewer_id = allocation["allocated_interviewer_id"]
    professional = approved_professional(db, interviewer_id, None)
    if professional["email"] == booking["candidate_email"]:
        raise HTTPException(409, "A candidate cannot conduct their own interview.")
    for org_id in filter(None, [booking["org_id"], booking.get("college_id")]):
        if db.recruitment_memberships.find_one({"_id": key(org_id, interviewer_id), "active": True}):
            raise HTTPException(409, "Choose an independent interviewer outside the hiring organization and referring college.")
    if booking["job_snapshot"]["domain"].casefold() not in {item.casefold() for item in professional["expertise"]}:
        raise HTTPException(422, "Choose a verified interviewer with matching domain expertise.")
    current = now()
    horizon = current + SLOT_HORIZON
    busy = list(db.recruitment_bookings.find({
        "_id": {"$ne": booking_id}, "status": {"$in": OCCUPIED},
        "start": {"$lt": horizon}, "end": {"$gt": current},
        "$or": [{"interviewer_id": interviewer_id}, {"candidate_email": booking["candidate_email"]}],
    }, {"start": 1, "end": 1}).limit(10001))
    if len(busy) > 10000:
        raise HTTPException(503, "The schedule is too busy to suggest times safely. Enter a time manually; assignment will check it.")
    return {"items": suggested_slots(booking.get("availability", []), professional.get("availability", []),
                                      busy, duration_minutes, current),
            "duration_minutes": duration_minutes, "horizon_end": horizon, "timezone": "UTC",
            "booking_version": booking["version"]}


@router.get("/bookings/{booking_id}/calendar")
def calendar(booking_id: str, response: Response, db=Depends(recruitment_db), user=Depends(require_user)):
    response.headers["Cache-Control"] = "no-store"
    booking = get_record(db, "recruitment_bookings", booking_id)
    access = role_for_booking(db, booking, user)
    if access not in {"owner", "recruiter", "viewer", "admin", "candidate", "interviewer"}:
        raise HTTPException(403, "The calendar is available only to confirmed participants and the hiring team.")
    if (booking["status"] not in CONFIRMED_STATES
            and not (booking["status"] == "cancelled" and booking.get("accepted_at"))):
        raise HTTPException(409, "The interviewer must accept the offer before the appointment can be added to a calendar.")
    if not booking.get("start") or not booking.get("end"):
        raise HTTPException(409, "No appointment has been scheduled.")
    try:
        content = calendar_document(booking, now())
    except (ValueError, TypeError):
        raise HTTPException(409, "This appointment needs a valid schedule before calendar export.")
    return {"filename": "interviewspar-" + key(booking_id)[:16] + ".ics", "content": content}
