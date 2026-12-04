"""Explicit platform approval and a consent-scoped, paginated college pipeline."""
import re
from typing import Literal

from bson.codec_options import CodecOptions
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field

from app.database import get_db
from app.routes.auth import require_user
from app.recruitment.core import (
    audit, disclosed_decision, now, org_access, require_admin, transact, user_id,
)
from app.recruitment.schemas import Input
from app.recruitment.listing import booking_page

router = APIRouter(prefix="/recruitment", tags=["organization onboarding and placements"])


def flow_db(db=Depends(get_db)):
    return db.with_options(codec_options=CodecOptions(tz_aware=True))


class ApprovalRequest(Input):
    version: int = Field(ge=0)
    message: str = Field(min_length=20, max_length=2000)


@router.post("/organizations/{org_id}/approval-request")
def request_approval(org_id: str, body: ApprovalRequest, db=Depends(flow_db), user=Depends(require_user)):
    def create(session):
        org, _ = org_access(db, org_id, user, owner=True, session=session)
        if org.get("verification") not in {"unverified", "rejected"}:
            raise HTTPException(409, "Only a new or rejected organization can request approval. Contact support about a suspension.")
        if org.get("version", 0) != body.version:
            raise HTTPException(409, "Organization changed. Refresh before submitting.")
        result = db.recruitment_organizations.update_one({"_id": org_id, "version": body.version}, {
            "$set": {"verification": "pending", "approval_request": {"message": body.message,
                      "requested_at": now(), "requested_by": user_id(user)}}, "$inc": {"version": 1},
        }, session=session)
        if not result.modified_count:
            raise HTTPException(409, "Organization changed. Refresh before submitting.")
        audit(db, user, "organization_approval_requested", org_id, org_id, session=session)
        return {"message": "Request sent to platform administration. Your organization can start partner and interview work after approval."}
    return transact(db, create)


@router.get("/organization-reviews")
def organization_reviews(q: str = Query("", max_length=120),
        kind: Literal["all", "company", "college"] = "all",
        status: Literal["all", "unverified", "pending", "approved", "rejected", "suspended"] = "all",
        offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100),
        db=Depends(flow_db), user=Depends(require_user)):
    require_admin(user)
    query = {}
    if kind != "all":
        query["kind"] = kind
    if status != "all":
        query["verification"] = status
    if q.strip():
        query["name"] = {"$regex": re.escape(q.strip()), "$options": "i"}
    items = list(db.recruitment_organizations.find(query).sort([("created_at", -1), ("_id", -1)]).skip(offset).limit(limit))
    total = db.recruitment_organizations.count_documents(query)
    return {"items": items, "total": total, "offset": offset, "limit": limit, "has_more": offset + len(items) < total}


@router.get("/quote-queue")
def quote_queue(offset: int = Query(0, ge=0, le=1000000), db=Depends(flow_db), user=Depends(require_user)):
    require_admin(user)
    return booking_page(db, {"status": "offered", "quote_id": None}, user, offset, 25, "newest")


@router.get("/learner-overview")
def learner_overview(db=Depends(flow_db), user=Depends(require_user)):
    query = {"email": str(user["email"]).strip().lower(), "status": "pending", "expires_at": {"$gt": now()}}
    invitations = []
    count = 0
    if user.get("email_verified"):
        count = db.recruitment_invitations.count_documents(query)
        invitations = list(db.recruitment_invitations.find(query, {"org_name": 1, "kind": 1, "expires_at": 1}).sort("created_at", -1).limit(3))
    interviews = booking_page(db, {"candidate_user_id": user_id(user)}, user, 0, 3)
    return {"invitations": invitations, "invitation_count": count, "interviews": interviews,
            "email_verified": user.get("email_verified", False)}


def college_interview_status(booking):
    """This summary never inherits an administrator's/company member's wider view."""
    released = bool(booking.get("release_to_college") and booking.get("released_evaluation"))
    return {field: booking.get(field) for field in ("_id", "org_name", "status", "start", "end", "round_label")} | {
        "job_snapshot": {"title": booking.get("job_snapshot", {}).get("title", "Interview")},
        "decision": disclosed_decision(booking) if released else "pending", "feedback_released": released,
    }


@router.get("/organizations/{org_id}/student-status")
def student_status(org_id: str, q: str = Query("", max_length=120),
        participation: Literal["all", "invited", "accepted", "declined", "withdrawn"] = "all",
        screening: Literal["all", "pending", "passed", "not_selected"] = "all",
        offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100),
        db=Depends(flow_db), user=Depends(require_user)):
    org_access(db, org_id, user, kind="college")
    query = {"org_id": org_id}
    if participation != "all":
        query["status"] = participation
    if screening != "all":
        query["screening"] = screening
    if q.strip():
        pattern = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"name": pattern}, {"email": pattern}]
    fields = {field: 1 for field in ("name", "email", "status", "screening", "screening_note",
                                    "share_with_employers", "version", "created_at")}
    items = list(db.recruitment_students.find(query, fields).sort([("created_at", -1), ("_id", -1)]).skip(offset).limit(limit))
    scope = {"college_id": org_id, "college_consent": True}
    progress = {}
    if items:
        for group in db.recruitment_bookings.aggregate([
            {"$match": {**scope, "candidate_email": {"$in": [row["email"] for row in items]}}},
            {"$sort": {"created_at": -1, "_id": -1}},
            {"$group": {"_id": "$candidate_email", "count": {"$sum": 1}, "latest": {"$first": "$$ROOT"}}},
        ]):
            progress[group["_id"]] = group
    for row in items:
        group = progress.get(row["email"])
        row["interview_count"] = group["count"] if group else 0
        row["latest_interview"] = college_interview_status(group["latest"]) if group else None
    # Cohort totals are deliberately unfiltered; the result count below follows filters.
    summary = {"students": db.recruitment_students.count_documents({"org_id": org_id}),
        "accepted": db.recruitment_students.count_documents({"org_id": org_id, "status": "accepted"}),
        "invited": db.recruitment_students.count_documents({"org_id": org_id, "status": "invited"}),
        "screened_passed": db.recruitment_students.count_documents({"org_id": org_id, "status": "accepted", "screening": "passed"}),
        "employer_sharing": db.recruitment_students.count_documents({"org_id": org_id, "status": "accepted", "share_with_employers": True})}
    interviews = {"total": 0}
    for group in db.recruitment_bookings.aggregate([
        {"$match": scope}, {"$group": {"_id": "$status", "count": {"$sum": 1}}},
    ]):
        interviews[group["_id"]] = group["count"]
        interviews["total"] += group["count"]
    total = db.recruitment_students.count_documents(query)
    return {"items": items, "summary": summary, "interviews": interviews, "total": total,
            "offset": offset, "limit": limit, "has_more": offset + len(items) < total}
