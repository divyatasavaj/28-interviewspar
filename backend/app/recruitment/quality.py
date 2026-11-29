"""Private, evidence-backed company reviews of interviewer work, not hiring scores."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field

from app.recruitment.core import (
    audit, booking_resources, gate_resources, get_record, key, now, require_admin,
    require_booking_staff, role_for_booking, save_booking, transact, user_id,
)
from app.recruitment.schemas import Input
from app.routes.auth import require_user
from app.routes.recruitment import recruitment_db

router = APIRouter(prefix="/recruitment", tags=["interviewer quality"])


class QualityReview(Input):
    version: int = Field(strict=True, ge=0)
    evaluation_revision: int = Field(strict=True, ge=1)
    evidence_quality: int = Field(strict=True, ge=1, le=5)
    job_relevance: int = Field(strict=True, ge=1, le=5)
    professionalism: int = Field(strict=True, ge=1, le=5)
    note: str = Field(min_length=20, max_length=2000)


def review_access(db, booking, user):
    role = role_for_booking(db, booking, user)
    if role not in {"owner", "recruiter", "viewer", "admin", "interviewer"}:
        raise HTTPException(404, "Interviewer quality review not found")
    return role


@router.get("/bookings/{booking_id}/quality-review")
def booking_quality(booking_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    booking = get_record(db, "recruitment_bookings", booking_id)
    review_access(db, booking, user)
    revision = (booking.get("evaluation") or {}).get("revision")
    review = db.recruitment_quality_reviews.find_one({"booking_id": booking_id, "evaluation_revision": revision})
    return {"review": review}


@router.post("/bookings/{booking_id}/quality-review", status_code=201)
def create_review(booking_id: str, body: QualityReview, db=Depends(recruitment_db), user=Depends(require_user)):
    def create(session):
        booking = get_record(db, "recruitment_bookings", booking_id, session)
        require_booking_staff(db, booking, user, session=session)
        gate_resources(db, booking_resources(booking), session)
        evaluation = booking.get("evaluation") or {}
        if booking["status"] != "reviewed" or evaluation.get("revision") != body.evaluation_revision:
            raise HTTPException(409, "Review the current evaluation before recording interviewer quality.")
        review_id = key(booking_id, str(body.evaluation_revision))
        if db.recruitment_quality_reviews.find_one({"_id": review_id}, session=session):
            raise HTTPException(409, "Quality was already recorded for this evaluation revision.")
        row = {"_id": review_id, "booking_id": booking_id, "org_id": booking["org_id"],
               "interviewer_id": booking["interviewer_id"], "interviewer_name": booking["interviewer_name"],
               "reviewer_id": user_id(user), "created_at": now(),
               **body.model_dump(exclude={"version"})}
        # A concurrent correction must not accept a review of superseded evidence.
        save_booking(db, booking, body.version, session)
        db.recruitment_quality_reviews.insert_one(row, session=session)
        audit(db, user, "interviewer_quality_reviewed", booking_id, booking["org_id"],
              {"evaluation_revision": body.evaluation_revision}, session)
        return {"message": "Interviewer quality review saved.", "review": row}
    return transact(db, create)


def quality_summary(db, query, offset, limit):
    # A correction creates another revision, but the latest company review of
    # each interview counts only once. These are observed reviews, not rank scores.
    pipeline = [{"$match": query}, {"$sort": {"created_at": -1, "_id": -1}},
                {"$group": {"_id": "$booking_id", "review": {"$first": "$$ROOT"}}},
                {"$replaceRoot": {"newRoot": "$review"}},
                {"$group": {"_id": "$interviewer_id", "name": {"$first": "$interviewer_name"},
                    "review_count": {"$sum": 1}, "last_review_at": {"$max": "$created_at"},
                    **{field: {"$avg": "$" + field} for field in ("evidence_quality", "job_relevance", "professionalism")}}},
                {"$sort": {"last_review_at": -1, "_id": 1}},
                {"$skip": offset}, {"$limit": limit + 1}]
    rows = list(db.recruitment_quality_reviews.aggregate(pipeline))
    return {"items": rows[:limit], "has_more": len(rows) > limit, "offset": offset, "limit": limit,
            "basis": "Latest company quality review per interview; dimensions are averages out of 5. No automatic ranking or suspension."}


@router.get("/quality")
def platform_quality(offset: int = Query(0, ge=0, le=100000), limit: int = Query(20, ge=1, le=50),
                     db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    return quality_summary(db, {}, offset, limit)


@router.get("/professional/quality")
def own_quality(db=Depends(recruitment_db), user=Depends(require_user)):
    return quality_summary(db, {"interviewer_id": user_id(user)}, 0, 1)
