"""Conflict-safe scheduling, attendance attestations, evaluations and decisions."""
from copy import deepcopy
from bson import ObjectId

from fastapi import APIRouter, Depends, HTTPException

from app.recruitment import schemas as schema
from app.recruitment.allocation_booking import booking_allocation, reserve_allocation, release_reservation
from app.recruitment.core import (
    audit, booking_resources, booking_view, gate_resources, get_record, key, now, org_access,
    require_booking_staff, role_for_booking, save_booking, transact, user_id,
)
from app.routes.auth import require_user
from app.routes.recruitment import recruitment_db

router = APIRouter(prefix="/recruitment", tags=["recruitment interviews"])
OCCUPIED = ["offered", "scheduled", "in_progress", "correction_requested"]


def fits(windows, start, end):
    return any(window["start"] <= start and window["end"] >= end for window in windows)


def approved_professional(db, professional_id, session):
    professional = get_record(db, "recruitment_professionals", professional_id, session)
    if professional["status"] != "approved":
        raise HTTPException(409, "This professional is not currently approved.")
    if not ObjectId.is_valid(professional_id):
        raise HTTPException(409, "The interviewer's account is unavailable. Choose a currently verified professional.")
    account = db.users.find_one({"_id": ObjectId(professional_id)}, projection={"email_verified": 1}, session=session)
    if not account or account.get("email_verified") is not True:
        raise HTTPException(409, "The interviewer must have a current email-verified account.")
    return professional


def independent_professional(db, booking, professional_id, session):
    org_ids = list(filter(None, [booking["org_id"], booking.get("college_id")]))
    gate_resources(db, ["organization:" + org_id for org_id in org_ids], session)
    for org_id in org_ids:
        if db.recruitment_memberships.find_one({
            "_id": key(org_id, professional_id), "active": True,
        }, session=session):
            raise HTTPException(409, "Choose an independent interviewer outside the hiring organization and referring college.")


def check_conflicts(db, booking, professional_id, start, end, session):
    overlapping = db.recruitment_bookings.find_one({
        "_id": {"$ne": booking["_id"]}, "status": {"$in": OCCUPIED},
        "start": {"$lt": end}, "end": {"$gt": start},
        "$or": [{"interviewer_id": professional_id}, {"candidate_email": booking["candidate_email"]}],
    }, session=session)
    if overlapping:
        raise HTTPException(409, "The interviewer or candidate already has an overlapping interview.")


@router.put("/bookings/{booking_id}/availability")
def candidate_availability(booking_id: str, body: schema.CandidateAvailability, db=Depends(recruitment_db), user=Depends(require_user)):
    def update(session):
        booking = get_record(db, "recruitment_bookings", booking_id, session)
        if role_for_booking(db, booking, user, session) != "candidate":
            raise HTTPException(403, "Only the accepted candidate can update their availability.")
        if booking["status"] not in {"awaiting_assignment", "offered", "declined", "scheduled"}:
            raise HTTPException(409, "Availability cannot be changed after this interview starts or ends.")
        windows = [window.model_dump() for window in body.availability]
        if any(window["end"] <= now() for window in windows):
            raise HTTPException(422, "Use future availability windows.")
        gate_resources(db, booking_resources(booking), session)
        if booking["status"] in {"offered", "scheduled"} and not fits(windows, booking["start"], booking["end"]):
            raise HTTPException(409, "Keep the current appointment available until the company reschedules it. You can add alternative windows now.")
        booking["availability"] = windows
        save_booking(db, booking, body.version, session)
        audit(db, user, "candidate_availability_updated", booking_id, booking["org_id"], session=session)
        return {"message": "Availability saved."}
    return transact(db, update)


@router.post("/bookings/{booking_id}/assignment")
def assign(booking_id: str, body: schema.Assignment, db=Depends(recruitment_db), user=Depends(require_user)):
    def schedule(session):
        booking = get_record(db, "recruitment_bookings", booking_id, session)
        require_booking_staff(db, booking, user, session=session)
        org_access(db, booking["org_id"], user, write=True, session=session, approved=True)
        if booking["status"] not in {"awaiting_assignment", "offered", "declined", "scheduled"}:
            raise HTTPException(409, "This interview cannot be assigned or rescheduled in its current state.")
        allocation = booking_allocation(db, booking, body.allocation_id, session)
        professional_id = allocation["allocated_interviewer_id"]
        gate_resources(db, booking_resources(booking, professional_id) + ["opportunity:" + value for value in filter(None, [body.allocation_id, booking.get("allocation_id")])], session)
        professional = approved_professional(db, professional_id, session)
        from app.recruitment.opportunities import matching
        if not matching(professional, allocation):
            raise HTTPException(409, "The allocated interviewer no longer meets the posting's verified requirements.")
        if professional["email"] == booking["candidate_email"]:
            raise HTTPException(409, "A candidate cannot conduct their own interview.")
        independent_professional(db, booking, professional_id, session)
        if booking["job_snapshot"]["domain"].casefold() not in {item.casefold() for item in professional["expertise"]}:
            raise HTTPException(422, "Choose a verified interviewer with matching domain expertise.")
        if body.start <= now():
            raise HTTPException(422, "Choose a future interview time.")
        if not fits(booking["availability"], body.start, body.end) or not fits(professional["availability"], body.start, body.end):
            raise HTTPException(409, "The complete appointment must fit both availability windows.")
        check_conflicts(db, booking, professional_id, body.start, body.end, session)
        previous_interviewer_id = booking.get("interviewer_id")
        changing_terms = booking.get("allocation_id") != body.allocation_id
        changing_professional = previous_interviewer_id != professional_id
        if (changing_professional or changing_terms) and booking["finance"]["collection_status"] not in {"pending", "test_failed"}:
            raise HTTPException(409, "Resolve the collected test charge before changing the paid assignment.")
        if changing_professional or changing_terms:
            booking["quote_id"] = None
        reserve_allocation(db, booking, allocation, session)
        booking.update(interviewer_id=professional_id, interviewer_name=professional["name"],
                       start=body.start, end=body.end, meeting_url=body.meeting_url, status="offered",
                       candidate_joined_at=None, interviewer_joined_at=None)
        save_booking(db, booking, body.version, session)
        audit(db, user, "assignment_offered", booking_id, booking["org_id"],
              {"interviewer_id": professional_id, "allocation_id": body.allocation_id, "previous_interviewer_id": previous_interviewer_id,
               "start": body.start, "end": body.end}, session)
        return booking_view(db, booking, user, session)
    return transact(db, schedule)


@router.post("/bookings/{booking_id}/actions")
def booking_action(booking_id: str, body: schema.Action, db=Depends(recruitment_db), user=Depends(require_user)):
    def action(session):
        booking = get_record(db, "recruitment_bookings", booking_id, session)
        access = role_for_booking(db, booking, user, session)
        gate_resources(db, booking_resources(booking) + ["organization:" + booking["org_id"]] + (["opportunity:" + booking["allocation_id"]] if booking.get("allocation_id") else []), session)
        operation = body.action
        status = booking["status"]
        staff_operations = {"no_show", "request_correction", "review", "release_feedback", "shortlist", "hold", "reject", "hire"}
        if operation in staff_operations:
            if not (operation == "no_show" and access == "interviewer"):
                require_booking_staff(db, booking, user, session=session)
            if booking.get("candidate_user_id") == user_id(user):
                raise HTTPException(403, "Another hiring team member must review your interview.")
        if operation in {"accept_offer", "decline_offer"}:
            if access != "interviewer" or status != "offered":
                raise HTTPException(409, "Only the assigned interviewer can respond to a current offer.")
            if operation == "accept_offer":
                approved_professional(db, user_id(user), session)
                company = get_record(db, "recruitment_organizations", booking["org_id"], session)
                if company.get("verification") != "approved":
                    raise HTTPException(409, "The company needs current platform approval before this interview offer can be confirmed.")
                independent_professional(db, booking, user_id(user), session)
                if booking.get("allocation_id"):
                    booking_allocation(db, booking, booking["allocation_id"], session)
                if not body.conflict_clear:
                    raise HTTPException(422, "Confirm that you have no conflict of interest before accepting.")
                quote = db.recruitment_quotes.find_one({"_id": booking.get("quote_id")}, session=session)
                if not quote or not quote.get("approved_at"):
                    raise HTTPException(409, "The company owner must approve the quotation before you accept.")
                if booking["start"] <= now():
                    raise HTTPException(409, "This offered time has passed. Ask the company to reschedule.")
                check_conflicts(db, booking, user_id(user), booking["start"], booking["end"], session)
                booking.update(status="scheduled", conflict_attested_at=now(), accepted_at=now())
            else:
                if len(body.note) < 5:
                    raise HTTPException(422, "Provide a short reason for declining.")
                booking.update(status="declined", decline_note=body.note)
        elif operation == "join":
            if status not in {"scheduled", "in_progress"} or access not in {"candidate", "interviewer"}:
                raise HTTPException(409, "Only confirmed participants can check into a scheduled interview.")
            if access == "candidate":
                booking["candidate_joined_at"] = booking.get("candidate_joined_at") or now()
            else:
                approved_professional(db, user_id(user), session)
                booking["interviewer_joined_at"] = booking.get("interviewer_joined_at") or now()
                booking["status"] = "in_progress"
        elif operation == "cancel":
            if access not in {"owner", "recruiter", "admin", "candidate", "interviewer"}:
                raise HTTPException(403, "You cannot cancel this interview.")
            if status not in {"invited", "awaiting_assignment", "offered", "declined", "scheduled", "in_progress"}:
                raise HTTPException(409, "This interview can no longer be cancelled.")
            if len(body.note) < 5:
                raise HTTPException(422, "Provide the cancellation reason.")
            if not booking.get("candidate_joined_at") and not booking.get("interviewer_joined_at"):
                release_reservation(db, booking, session)
            booking.update(status="cancelled", cancellation_note=body.note)
            db.recruitment_invitations.update_many({"booking_id": booking_id, "status": "pending"},
                                                   {"$set": {"status": "cancelled"}}, session=session)
        elif operation == "no_show":
            if status not in {"scheduled", "in_progress"} or booking["end"] > now():
                raise HTTPException(409, "No-show can be recorded after the scheduled interview ends.")
            if booking.get("candidate_joined_at") and booking.get("interviewer_joined_at"):
                raise HTTPException(409, "Both participants checked in. Use a complaint for attendance concerns.")
            if len(body.note) < 5:
                raise HTTPException(422, "Provide an attendance explanation.")
            booking.update(status="no_show", no_show_note=body.note)
        elif operation == "request_correction":
            if status not in {"evaluated", "reviewed"} or len(body.note) < 10:
                raise HTTPException(422, "A submitted evaluation and correction reason are required.")
            booking.update(status="correction_requested", correction_note=body.note)
        elif operation == "review":
            if status != "evaluated":
                raise HTTPException(409, "Review requires a submitted evaluation.")
            booking["status"] = "reviewed"
            booking["reviewed_at"] = now()
        elif operation == "release_feedback":
            if status != "reviewed":
                raise HTTPException(409, "Review the evaluation before releasing feedback.")
            released = deepcopy(booking["evaluation"])
            released.pop("internal_notes", None)
            booking.update(released_evaluation=released, released_at=now(),
                           released_decision=booking.get("decision", "pending"),
                           released_decision_revision=released["revision"],
                           release_to_college=body.release_to_college and bool(booking.get("college_consent")))
        elif operation in {"shortlist", "hold", "reject", "hire"}:
            if status != "reviewed":
                raise HTTPException(409, "Review the evaluation before making a hiring decision.")
            booking.update(decision=operation, decision_note=body.note, decision_at=now(),
                           decision_revision=booking["evaluation"]["revision"])
        else:
            raise HTTPException(422, "Unsupported interview action")
        save_booking(db, booking, body.version, session)
        audit(db, user, operation, booking_id, booking["org_id"],
              {"note": body.note, "evaluation_revision": (booking.get("evaluation") or {}).get("revision")}, session)
        return booking_view(db, booking, user, session)
    return transact(db, action)


@router.post("/bookings/{booking_id}/evaluation")
def submit_evaluation(booking_id: str, body: schema.Evaluation, db=Depends(recruitment_db), user=Depends(require_user)):
    def submit(session):
        booking = get_record(db, "recruitment_bookings", booking_id, session)
        if booking.get("interviewer_id") != user_id(user):
            raise HTTPException(404, "Assigned interview not found")
        gate_resources(db, booking_resources(booking), session)
        approved_professional(db, user_id(user), session)
        independent_professional(db, booking, user_id(user), session)
        if booking["status"] not in {"in_progress", "correction_requested"}:
            raise HTTPException(409, "Evaluation requires an interview in progress or a requested correction.")
        if not (booking.get("candidate_joined_at") and booking.get("interviewer_joined_at")):
            raise HTTPException(409, "Both participants must confirm attendance before evaluation.")
        criteria = {row["id"]: row for row in booking["job_snapshot"]["criteria"]}
        if {row.criterion_id for row in body.ratings} != set(criteria) or len(body.ratings) != len(criteria):
            raise HTTPException(422, "Provide one evidence-backed rating for every saved criterion.")
        if any(row.score is not None and row.score > criteria[row.criterion_id]["max_score"] for row in body.ratings):
            raise HTTPException(422, "A score exceeds its criterion's configured maximum.")
        previous = booking.get("evaluation")
        history = booking.setdefault("evaluation_history", [])
        if len(history) >= 20:
            raise HTTPException(409, "Evaluation revision limit reached. Contact the platform administrator.")
        if previous:
            history.append(previous)
        booking["evaluation"] = {
            **body.model_dump(exclude={"version"}), "revision": len(history) + 1,
            "submitted_at": now(), "interviewer_id": user_id(user),
        }
        # A corrected evaluation needs a fresh company decision. Previously
        # released evidence/outcomes stay intact until another explicit release.
        booking.update(decision="pending", decision_note="", decision_at=None,
                       decision_revision=None, reviewed_at=None)
        booking["status"] = "evaluated"
        if booking["finance"]["payout_status"] != "test_paid":
            booking["finance"]["payout_status"] = "pending_review"
        save_booking(db, booking, body.version, session)
        audit(db, user, "evaluation_submitted", booking_id, booking["org_id"],
              {"revision": len(history) + 1}, session)
        return booking_view(db, booking, user, session)
    return transact(db, submit)
