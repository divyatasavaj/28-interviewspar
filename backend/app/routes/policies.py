"""Public policy details and private, manually reviewed data requests."""
from typing import Literal

from bson.codec_options import CodecOptions
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.database import get_db
from app.policies import public_policies
from app.recruitment.core import admin, identifier, now, require_admin, user_id
from app.routes.auth import require_user

router = APIRouter(prefix="/policies", tags=["policies"])


def policy_db(db=Depends(get_db)):
    return db.with_options(codec_options=CodecOptions(tz_aware=True))


class DataRequest(BaseModel):
    kind: Literal["access", "correction", "deletion", "withdrawal", "complaint"]
    message: str = Field(min_length=10, max_length=2000)

    @field_validator("message")
    @classmethod
    def nonblank(cls, value):
        if len(value.strip()) < 10:
            raise ValueError("Please briefly describe the request (at least 10 characters).")
        return value.strip()


class RequestResolution(BaseModel):
    version: int = Field(ge=0)
    status: Literal["in_review", "resolved", "declined"]
    response: str = Field(min_length=10, max_length=2000)

    @field_validator("response")
    @classmethod
    def nonblank(cls, value):
        if len(value.strip()) < 10:
            raise ValueError("A useful response to the requester is required.")
        return value.strip()


@router.get("")
def policies():
    return public_policies()


@router.get("/requests")
def requests(scope: Literal["mine", "all"] = "mine", offset: int = Query(0, ge=0, le=10000),
             db=Depends(policy_db), user=Depends(require_user)):
    if scope == "all":
        require_admin(user)
    query = {} if scope == "all" else {"user_id": user_id(user)}
    items = list(db.privacy_requests.find(query).sort([("created_at", -1), ("_id", -1)]).skip(offset).limit(21))
    return {"items": items[:20], "has_more": len(items) > 20, "can_manage": admin(user)}


@router.post("/requests", status_code=201)
def create_request(body: DataRequest, db=Depends(policy_db), user=Depends(require_user)):
    row = {
        "_id": identifier(), "user_id": user_id(user), **body.model_dump(),
        "status": "pending", "version": 0, "created_at": now(), "history": [],
    }
    db.privacy_requests.insert_one(row)
    return {**row, "notice": "Request received for manual review. No account data has been deleted or changed."}


@router.patch("/requests/{request_id}")
def resolve_request(request_id: str, body: RequestResolution, db=Depends(policy_db), user=Depends(require_user)):
    require_admin(user)
    row = db.privacy_requests.find_one({"_id": request_id})
    if not row:
        raise HTTPException(404, "Request not found.")
    if row["status"] in {"resolved", "declined"}:
        raise HTTPException(409, "This request is closed. A new request can be submitted for further review.")
    if row.get("deletion_confirmed_at") and body.status == "resolved":
        raise HTTPException(409, "Use the reviewed deletion action to complete a confirmed account deletion.")
    if row["version"] != body.version:
        raise HTTPException(409, "Request changed. Refresh before responding.")
    event = {"status": body.status, "response": body.response, "at": now(), "reviewer_id": user_id(user)}
    updated = db.privacy_requests.update_one({"_id": request_id, "version": body.version}, {
        "$set": {"status": body.status, "response": body.response, "updated_at": event["at"], **({"account_deletion_active": False} if body.status == "declined" else {})},
        "$inc": {"version": 1}, "$push": {"history": event},
    })
    if updated.modified_count != 1:
        raise HTTPException(409, "Request changed. Refresh before responding.")
    if row.get("deletion_confirmed_at") and body.status == "declined":
        from bson import ObjectId
        db.users.update_one({"_id": ObjectId(row["user_id"])}, {"$unset": {"deletion_pending": ""}})
    return {"message": "Response saved. Only mark resolved after the requested work has actually been completed."}
