"""Transactional in-app updates and an opt-in, retryable SMTP outbox."""
import asyncio
import logging
from datetime import timedelta

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from pymongo import ReturnDocument

from app.mail import app_url, mail_ready, send_email
from app.recruitment.core import get_record, key, now, role_for_booking, user_id
from app.recruitment.schemas import Input
from app.routes.auth import require_user
from app.routes.recruitment import recruitment_db

router = APIRouter(prefix="/recruitment", tags=["recruitment updates"])
logger = logging.getLogger(__name__)

# Messages never contain meeting links, evaluation evidence, decisions or money.
EVENTS = {
    "assignment_offered": ("Interview time proposed", "A proposed interview time is ready. Open the interview to check the next step.", {"staff", "interviewer", "candidate"}),
    "accept_offer": ("Interview confirmed", "Your interview schedule is confirmed. Open the interview for the agreed time and joining details.", {"staff", "candidate"}),
    "decline_offer": ("Interview needs a new assignment", "The proposed assignment was declined. The hiring team can arrange another time or interviewer.", {"staff", "candidate"}),
    "candidate_availability_updated": ("Availability updated", "The candidate updated their available times. Check the interview before booking or changing the appointment.", {"staff"}),
    "cancel": ("Interview cancelled", "This interview was cancelled. Open its record for the current status and support options.", {"staff", "interviewer", "candidate"}),
    "no_show": ("Attendance review recorded", "An attendance review was recorded. Open the interview if you need to review it or raise a concern.", {"staff", "interviewer", "candidate"}),
    "evaluation_submitted": ("Evaluation ready for review", "The interviewer submitted an evaluation. The hiring team can review its evidence and decide when to release feedback.", {"staff"}),
    "request_correction": ("Evaluation correction requested", "The hiring team requested a correction. Open the interview to review the request.", {"interviewer"}),
    "review": ("Evaluation reviewed", "The hiring team reviewed your submitted evaluation.", {"interviewer"}),
    "release_feedback": ("Interview feedback available", "The hiring team released or updated your interview feedback. Open the interview to read the shared report.", {"candidate", "college"}),
    "test_quote_approved": ("Interview quotation approved", "The company owner approved the test quotation. Open the assignment to check the next step. No real money has moved.", {"interviewer"}),
}


def event_recipients(booking, event, memberships, actor_id):
    """Keep company-only activity away from candidates and assigned experts."""
    audiences = EVENTS[event][2]
    candidate, interviewer = booking.get("candidate_user_id"), booking.get("interviewer_id")
    recipients = {}
    if "staff" in audiences:
        for member in memberships:
            if member["org_id"] == booking["org_id"] and member["user_id"] not in {candidate, interviewer}:
                recipients[member["user_id"]] = "staff"
    if "college" in audiences and booking.get("college_consent") and booking.get("release_to_college"):
        for member in memberships:
            if member["org_id"] == booking.get("college_id") and member["user_id"] not in {candidate, interviewer}:
                recipients.setdefault(member["user_id"], "college")
    if "candidate" in audiences and candidate:
        recipients[candidate] = "candidate"
    if "interviewer" in audiences and interviewer:
        recipients[interviewer] = "interviewer"
    recipients.pop(actor_id, None)
    return recipients


def account_for(db, recipient, session=None):
    uid = ObjectId(recipient) if ObjectId.is_valid(recipient) else recipient
    return db.users.find_one({"_id": uid}, session=session)


def notify_event(db, actor, event, booking_id, session=None, details=None):
    if event not in EVENTS:
        from app.recruitment.workflow_updates import workflow_event
        workflow_event(db, actor, event, booking_id, session)
        return
    # Some audit entities (for example a quotation) belong to a booking. Keep
    # the original audit entity while targeting its explicitly linked booking.
    target_id = (details or {}).get("booking_id", booking_id)
    booking = db.recruitment_bookings.find_one({"_id": target_id}, session=session)
    if not booking:
        return
    booking_id = booking["_id"]
    memberships = list(db.recruitment_memberships.find({
        "org_id": {"$in": list(filter(None, [booking["org_id"], booking.get("college_id")]))},
        "active": True,
    }, session=session))
    stamp = now()
    title, message, _ = EVENTS[event]
    for recipient, audience in event_recipients(booking, event, memberships, user_id(actor)).items():
        account = account_for(db, recipient, session) or {}
        email_enabled = account.get("recruitment_email_updates") is True and account.get("email_verified") is True
        db.recruitment_notifications.update_one({"_id": key(booking_id, str(booking["version"]), event, recipient)}, {
            "$setOnInsert": {"user_id": recipient, "booking_id": booking_id,
                "event": event, "audience": audience, "title": title, "message": message,
                "created_at": stamp, "read_at": None, "email_state": "pending" if email_enabled else "suppressed",
                "attempts": 0, "next_attempt_at": stamp},
        }, upsert=True, session=session)
    previous = (details or {}).get("previous_interviewer_id")
    if event == "assignment_offered" and previous and previous != booking.get("interviewer_id"):
        account = account_for(db, previous, session) or {}
        db.recruitment_notifications.update_one({"_id": key(booking_id, str(booking["version"]), "assignment_removed", previous)}, {
            "$setOnInsert": {"user_id": previous, "booking_id": booking_id, "event": "assignment_removed",
                "audience": "former_interviewer", "title": "Interview assignment changed",
                "message": "An interview previously assigned to you has been reassigned. It is no longer in your active schedule. Contact the hiring team if you need help.",
                "created_at": stamp, "read_at": None, "email_state": "pending" if account.get("email_verified") is True and account.get("recruitment_email_updates") is True else "suppressed",
                "attempts": 0, "next_attempt_at": stamp},
        }, upsert=True, session=session)


def accessible(db, notification, user):
    if notification.get("entity_type"):
        from app.recruitment.workflow_updates import workflow_accessible
        return workflow_accessible(db, notification, user)
    booking = db.recruitment_bookings.find_one({"_id": notification["booking_id"]})
    if not booking:
        return False
    if notification["audience"] == "former_interviewer":
        return notification["user_id"] == user_id(user) and booking.get("interviewer_id") != user_id(user)
    try:
        role = role_for_booking(db, booking, user)
    except HTTPException:
        return False
    audience = notification["audience"]
    if audience == "staff":
        return role in {"owner", "recruiter", "viewer", "admin"}
    if audience == "college":
        return role == "college" and bool(booking.get("college_consent") and booking.get("release_to_college"))
    return role == audience


@router.get("/notifications")
def notifications(offset: int = Query(0, ge=0, le=100000), limit: int = Query(20, ge=1, le=50),
                  db=Depends(recruitment_db), user=Depends(require_user)):
    query = {"user_id": user_id(user)}
    rows = list(db.recruitment_notifications.find(query).sort([("created_at", -1), ("_id", -1)]).skip(offset).limit(limit + 1))
    # Recheck access after company membership, assignment or college sharing changes.
    items = [{**{field: row.get(field) for field in ("_id", "title", "message", "created_at", "read_at", "email_state")},
              "booking_id": None if row.get("audience") == "former_interviewer" else row.get("booking_id"),
              "path": row.get("path")}
             for row in rows[:limit] if accessible(db, row, user)]
    return {"items": items, "offset": offset, "limit": limit, "has_more": len(rows) > limit}


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    row = db.recruitment_notifications.find_one({"_id": notification_id, "user_id": user_id(user)})
    if not row or not accessible(db, row, user):
        raise HTTPException(404, "Update not found")
    db.recruitment_notifications.update_one({"_id": row["_id"], "user_id": user_id(user), "read_at": None}, {"$set": {"read_at": now()}})
    return {"message": "Update marked as read."}


class NotificationSettings(Input):
    email_enabled: bool = Field(strict=True)


@router.get("/notification-settings")
def notification_settings(db=Depends(recruitment_db), user=Depends(require_user)):
    return {"email_enabled": user.get("recruitment_email_updates") is True,
            "email_available": mail_ready(), "email_verified": user.get("email_verified") is True}


@router.put("/notification-settings")
def update_settings(body: NotificationSettings, db=Depends(recruitment_db), user=Depends(require_user)):
    if body.email_enabled and not user.get("email_verified"):
        raise HTTPException(403, "Verify your email before enabling email updates.")
    db.users.update_one({"_id": user["_id"]}, {"$set": {"recruitment_email_updates": body.email_enabled}})
    return {"message": "Interview email preference saved.", "email_enabled": body.email_enabled}


def deliver_notifications(db, stamp=None, batch_size=20):
    """Claim each message with a lease; SMTP is at-least-once, never exactly-once."""
    if not mail_ready():
        return
    stamp = stamp or now()
    for _ in range(batch_size):
        row = db.recruitment_notifications.find_one_and_update({
            "$or": [{"email_state": "pending", "next_attempt_at": {"$lte": stamp}},
                     {"email_state": "sending", "lease_until": {"$lte": stamp}}],
        }, {"$set": {"email_state": "sending", "lease_until": stamp + timedelta(minutes=2)}, "$inc": {"attempts": 1}},
            sort=[("created_at", 1)], return_document=ReturnDocument.AFTER)
        if not row:
            break
        claim = {"_id": row["_id"], "email_state": "sending", "attempts": row["attempts"]}
        user = account_for(db, row["user_id"])
        if (not user or not user.get("email_verified") or not user.get("recruitment_email_updates")
                or not accessible(db, row, user)):
            db.recruitment_notifications.update_one(claim, {"$set": {"email_state": "suppressed"}, "$unset": {"lease_until": ""}})
            continue
        try:
            path = row.get('path') or ('/recruitment?view=professional' if row.get("audience") == "former_interviewer" else '/recruitment?interview=' + row["booking_id"])
            if not path.startswith('/') or path.startswith('//'):
                raise ValueError('Invalid notification destination')
            send_email(user["email"], row["title"] + " · InterviewSpar",
                       row["message"] + "\n" + app_url(path)
                       + "\n\nManage email updates in Recruitment → Updates.")
        except Exception:
            db.recruitment_notifications.update_one(claim, {"$set": {
                "email_state": "failed" if row["attempts"] >= 5 else "pending",
                "next_attempt_at": stamp + timedelta(minutes=min(60, 2 ** row["attempts"])),
            }, "$unset": {"lease_until": ""}})
            logger.warning("Interview update delivery failed; notification remains in the in-app inbox")
        else:
            db.recruitment_notifications.update_one(claim, {"$set": {"email_state": "sent", "sent_at": now()}, "$unset": {"lease_until": ""}})


async def notification_loop(db):
    while True:
        try:
            from app.erasure import reconcile_recent_erasures
            await asyncio.to_thread(reconcile_recent_erasures, db)
            from app.recruitment.workflow_updates import generate_reminders
            await asyncio.to_thread(generate_reminders, db)
            await asyncio.to_thread(deliver_notifications, db)
        except Exception:
            logger.warning("Interview update delivery check failed")
        await asyncio.sleep(30)
