"""User-confirmed account erasure, with visible holds and retained hiring records."""

from hashlib import sha256
from typing import Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from app.auth import verify_password
from app.recruitment.core import (
    gate_resources,
    get_record,
    now,
    require_admin,
    transact,
    user_id,
)
from app.recruitment.schemas import Input
from app.routes.auth import require_user
from app.routes.policies import policy_db
from app.erasure import PRIVATE_COLLECTIONS, erase_private_data, redact_retained

router = APIRouter(prefix="/policies", tags=["account erasure"])
TERMINAL = {"reviewed", "cancelled", "no_show", "declined"}


class ConfirmDeletion(Input):
    version: int = Field(strict=True, ge=0)
    current_password: str = Field(min_length=1, max_length=72)
    confirmation: Literal["DELETE MY ACCOUNT"]


class ExecuteDeletion(Input):
    version: int = Field(strict=True, ge=0)
    plan_hash: str = Field(min_length=64, max_length=64)
    narrative_reviewed: bool = Field(strict=True)
    retention_reason: str = Field(min_length=20, max_length=2000)


class Hold(Input):
    version: int = Field(strict=True, ge=0)
    active: bool = Field(strict=True)
    reason: str = Field(min_length=20, max_length=2000)


def erasure_plan(db, row, session=None):
    uid = row["user_id"]
    account = db.users.find_one({"_id": ObjectId(uid)}, session=session)
    if not account:
        return {
            "completed": True,
            "blockers": [],
            "retained_records": 0,
            "plan_hash": sha256((uid + "deleted").encode()).hexdigest(),
        }
    blockers = []
    if db.recruitment_memberships.find_one(
        {"user_id": uid, "active": True, "role": "owner"}, session=session
    ):
        blockers.append("Transfer organization ownership before deleting this account.")
    if (
        account.get("recruitment_admin")
        and db.users.count_documents({"recruitment_admin": True}, session=session) <= 1
    ):
        blockers.append(
            "Appoint another administrator before deleting the last administrator account."
        )
    booking_scope = {
        "$or": [
            {"candidate_user_id": uid},
            {"interviewer_id": uid},
            {"candidate_email": account["email"]},
        ]
    }
    bookings = list(
        db.recruitment_bookings.find(
            booking_scope, {"_id": 1, "version": 1, "status": 1}, session=session
        )
    )
    if any(booking["status"] not in TERMINAL for booking in bookings):
        blockers.append(
            "Finish or cancel active recruitment interviews before deletion."
        )
    if db.recruitment_cases.find_one(
        {
            "$or": [
                {"created_by": uid},
                {"booking_id": {"$in": [booking["_id"] for booking in bookings]}},
            ],
            "status": "open",
        },
        session=session,
    ):
        blockers.append("An open recruitment support case needs resolution first.")
    hold = db.privacy_holds.find_one({"_id": uid, "active": True}, session=session)
    if hold:
        blockers.append("Retention hold: " + hold["reason"])
    counts = {
        name: db[name].count_documents({"user_id": uid}, session=session)
        for name in PRIVATE_COLLECTIONS
    }
    # Fingerprint counts/revisions and holds, then recheck inside the deletion transaction.
    signature = repr(
        (
            uid,
            row["version"],
            account.get("token_version", 0),
            counts,
            sorted(
                (item["_id"], item.get("version", 0), item["status"])
                for item in bookings
            ),
            blockers,
        )
    )
    return {
        "completed": False,
        "confirmed": bool(row.get("deletion_confirmed_at")),
        "blockers": blockers,
        "private_records": counts,
        "retained_records": len(bookings),
        "plan_hash": sha256(signature.encode()).hexdigest(),
        "retention_notice": "Private preparation, resumes, credentials and contact details are removed. Completed hiring records, financial and audit references may be retained under the operator's documented retention policy; narrative evidence must be reviewed for identifying information. Backup copies must expire under the same policy, and restore must apply erasure records before use.",
    }


def deletion_request(db, request_id, user, session=None, admin_only=False):
    row = get_record(db, "privacy_requests", request_id, session)
    if admin_only:
        require_admin(user)
    elif row["user_id"] != user_id(user):
        require_admin(user)
    if row["kind"] != "deletion":
        raise HTTPException(409, "This is not an account deletion request.")
    return row


@router.get("/requests/{request_id}/deletion-plan")
def preview(request_id: str, db=Depends(policy_db), user=Depends(require_user)):
    row = deletion_request(db, request_id, user)
    return erasure_plan(db, row)


@router.post("/requests/{request_id}/confirm-deletion")
def confirm(
    request_id: str,
    body: ConfirmDeletion,
    db=Depends(policy_db),
    user=Depends(require_user),
):
    if not verify_password(body.current_password, user["hashed_password"]):
        raise HTTPException(400, "Current password is incorrect.")

    def save(session):
        row = deletion_request(db, request_id, user, session)
        if row["user_id"] != user_id(user) or row["status"] in {"resolved", "declined"}:
            raise HTTPException(
                409, "Only the account holder can confirm an open deletion request."
            )
        if row["version"] != body.version:
            raise HTTPException(409, "Request changed. Refresh before confirming.")
        if db.privacy_requests.find_one(
            {
                "user_id": user_id(user),
                "account_deletion_active": True,
                "_id": {"$ne": request_id},
            },
            session=session,
        ):
            raise HTTPException(
                409,
                "Another account deletion is already confirmed. Open that request instead.",
            )
        plan = erasure_plan(db, row, session)
        if plan["blockers"]:
            raise HTTPException(409, " ".join(plan["blockers"]))
        db.privacy_requests.update_one(
            {"_id": request_id, "version": body.version},
            {
                "$set": {
                    "deletion_confirmed_at": now(),
                    "account_deletion_active": True,
                    "status": "in_review",
                },
                "$inc": {"version": 1},
            },
            session=session,
        )
        db.users.update_one(
            {"_id": user["_id"]}, {"$set": {"deletion_pending": True}}, session=session
        )
        return {
            "message": "Deletion confirmed for administrator review. New activity is paused. You can view this request until deletion is completed."
        }

    return transact(db, save)


@router.put("/requests/{request_id}/retention-hold")
def set_hold(
    request_id: str, body: Hold, db=Depends(policy_db), user=Depends(require_user)
):
    require_admin(user)

    def save(session):
        row = deletion_request(db, request_id, user, session, admin_only=True)
        if row["version"] != body.version or row["status"] in {"resolved", "declined"}:
            raise HTTPException(
                409, "Request changed or closed. Refresh before updating the hold."
            )
        db.privacy_holds.replace_one(
            {"_id": row["user_id"]},
            {
                "_id": row["user_id"],
                "active": body.active,
                "reason": body.reason,
                "updated_by": user_id(user),
                "updated_at": now(),
            },
            upsert=True,
            session=session,
        )
        db.privacy_requests.update_one(
            {"_id": row["_id"], "version": body.version},
            {
                "$inc": {"version": 1},
                "$push": {
                    "history": {
                        "status": "in_review",
                        "response": (
                            "Retention hold added: "
                            if body.active
                            else "Retention hold removed: "
                        )
                        + body.reason,
                        "at": now(),
                        "reviewer_id": user_id(user),
                    }
                },
            },
            session=session,
        )
        return {"message": "Retention hold updated with an audit record."}

    return transact(db, save)


@router.post("/requests/{request_id}/execute-deletion")
def execute(
    request_id: str,
    body: ExecuteDeletion,
    db=Depends(policy_db),
    user=Depends(require_user),
):
    require_admin(user)
    if not body.narrative_reviewed:
        raise HTTPException(
            422,
            "Review retained narrative evidence and remove identifying information before completing deletion.",
        )

    def remove(session):
        row = deletion_request(db, request_id, user, session, admin_only=True)
        gate_resources(db, ["erasure:" + row["user_id"]], session)
        if row.get("deletion_completed_at"):
            return {"message": "This deletion was already completed."}
        if (
            row["version"] != body.version
            or row["status"] in {"resolved", "declined"}
            or not row.get("deletion_confirmed_at")
        ):
            raise HTTPException(
                409,
                "The account holder must confirm an open request first. Refresh this request.",
            )
        plan = erasure_plan(db, row, session)
        if plan["blockers"] or plan["plan_hash"] != body.plan_hash:
            raise HTTPException(
                409, "Deletion plan changed or has an active hold. Review it again."
            )
        account = db.users.find_one({"_id": ObjectId(row["user_id"])}, session=session)
        if not account:
            raise HTTPException(
                409, "Account was already removed. Review the previous erasure record."
            )
        uid = row["user_id"]
        erase_private_data(db, uid, session)
        redact_retained(db, uid, account["email"], session)
        db.privacy_requests.update_many(
            {"user_id": uid},
            {
                "$set": {
                    "message": "Account holder data removed",
                    "response": "Account removed. Any retained hiring/financial records follow the recorded retention review.",
                    "history": [],
                }
            },
            session=session,
        )
        db.privacy_requests.update_one(
            {"_id": request_id},
            {
                "$set": {
                    "status": "resolved",
                    "account_deletion_active": False,
                    "deletion_completed_at": now(),
                    "retention_reason": body.retention_reason,
                    "completed_by": user_id(user),
                },
                "$inc": {"version": 1},
            },
            session=session,
        )
        db.account_erasures.update_one(
            {"_id": uid},
            {
                "$setOnInsert": {
                    "completed_at": now(),
                    "request_id": request_id,
                    "email_hash": sha256(account["email"].encode()).hexdigest(),
                    "retention_reason": body.retention_reason,
                    "reviewer_id": user_id(user),
                }
            },
            upsert=True,
            session=session,
        )
        db.users.delete_one({"_id": account["_id"]}, session=session)
        return {
            "message": "Account, credentials and private preparation removed. Reviewed hiring/financial records remain under the recorded retention policy."
        }

    return transact(db, remove)


class CancelDeletion(Input):
    version: int = Field(strict=True, ge=0)


@router.post("/requests/{request_id}/cancel-deletion")
def cancel(
    request_id: str,
    body: CancelDeletion,
    db=Depends(policy_db),
    user=Depends(require_user),
):
    def save(session):
        row = deletion_request(db, request_id, user, session)
        if (
            row["user_id"] != user_id(user)
            or row["status"] in {"resolved", "declined"}
            or row["version"] != body.version
        ):
            raise HTTPException(
                409,
                "Only the account holder can cancel a current, open deletion request.",
            )
        db.privacy_requests.update_one(
            {"_id": request_id, "version": body.version},
            {
                "$set": {
                    "status": "declined",
                    "account_deletion_active": False,
                    "response": "Account holder cancelled deletion.",
                    "updated_at": now(),
                },
                "$inc": {"version": 1},
            },
            session=session,
        )
        db.users.update_one(
            {"_id": user["_id"]}, {"$unset": {"deletion_pending": ""}}, session=session
        )
        return {"message": "Deletion cancelled. You can use your account again."}

    return transact(db, save)
