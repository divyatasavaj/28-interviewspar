"""Small, consent-owned workflow tools, kept on the existing role pages."""

import csv
import io
from datetime import timedelta
from hashlib import sha256
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import EmailStr, Field, ValidationError

from app.auth import verify_password
from app.recruitment.core import (
    audit,
    email,
    gate_resources,
    get_record,
    identifier,
    invitation_result,
    key,
    new_invitation,
    now,
    org_access,
    transact,
    user_id,
    verified,
)
from app.recruitment.schemas import Input, Student
from app.routes.auth import require_user
from app.routes.recruitment import recruitment_db

router = APIRouter(prefix="/recruitment", tags=["workflow tools"])


class ImportCsv(Input):
    csv: str = Field(min_length=1, max_length=256000)


class ConfirmImport(ImportCsv):
    checksum: str = Field(min_length=64, max_length=64)
    request_id: str = Field(min_length=16, max_length=128, pattern=r"^[a-zA-Z0-9_-]+$")


def preview_csv(db, org_id, content, session=None):
    if len(content.encode("utf-8")) > 256000:
        raise HTTPException(422, "CSV must be smaller than 256 KB.")
    try:
        rows = list(csv.reader(io.StringIO(content.lstrip("\ufeff")), strict=True))
    except csv.Error:
        raise HTTPException(
            422, "CSV has an unfinished quoted value. Check the file and retry."
        ) from None
    if not rows or [value.strip().lower() for value in rows[0]] != ["name", "email"]:
        raise HTTPException(422, "Use exactly two headers: name,email.")
    rows = [
        (number, row)
        for number, row in enumerate(rows[1:], 2)
        if any(value.strip() for value in row)
    ]
    if not rows or len(rows) > 100:
        raise HTTPException(422, "Import between 1 and 100 students at a time.")
    items, seen = [], set()
    for number, values in rows:
        item = {
            "row": number,
            "name": values[0].strip() if values else "",
            "email": "",
            "error": None,
        }
        if len(values) != 2:
            item["error"] = "Expected two columns: name,email."
        else:
            item["email"] = email(values[1])
            try:
                student = Student(name=item["name"], email=item["email"])
                item.update(name=student.name, email=email(student.email))
            except ValidationError:
                item["error"] = "Enter a name (1–120 characters) and a valid email."
            if item["email"] in seen:
                item["error"] = "Duplicate email in this file."
            seen.add(item["email"])
            if db.recruitment_students.find_one(
                {"org_id": org_id, "email": item["email"]}, {"_id": 1}, session=session
            ):
                item["error"] = (
                    "Already on this college roster. Use the existing student record."
                )
        items.append(item)
    errors = sum(bool(item["error"]) for item in items)
    return {
        "items": items,
        "total": len(items),
        "errors": errors,
        "valid": len(items) - errors,
        "can_import": not errors,
        "checksum": sha256(content.encode()).hexdigest(),
    }


@router.post("/organizations/{org_id}/students/import-preview")
def student_import_preview(
    org_id: str, body: ImportCsv, db=Depends(recruitment_db), user=Depends(require_user)
):
    org_access(db, org_id, user, write=True, kind="college", approved=True)
    return preview_csv(db, org_id, body.csv)


@router.post("/organizations/{org_id}/students/import")
def import_students(
    org_id: str,
    body: ConfirmImport,
    db=Depends(recruitment_db),
    user=Depends(require_user),
):
    if sha256(body.csv.encode()).hexdigest() != body.checksum:
        raise HTTPException(409, "CSV changed. Preview it again before importing.")

    def create(session):
        org, _ = org_access(
            db, org_id, user, write=True, kind="college", approved=True, session=session
        )
        batch_id = key("college-import", org_id, body.request_id)
        previous = db.recruitment_imports.find_one({"_id": batch_id}, session=session)
        if previous:
            if previous["checksum"] != body.checksum:
                raise HTTPException(
                    409, "This import reference was already used for a different file."
                )
            return {
                "message": "This batch was already imported. Existing invitations can be renewed from Pending invitations.",
                "created": previous["created"],
                "invitations": [],
            }
        preview = preview_csv(db, org_id, body.csv, session)
        if not preview["can_import"]:
            raise HTTPException(
                409,
                "The roster changed or this file contains errors. Preview again; no students were imported.",
            )
        invitations = []
        for item in preview["items"]:
            student = {
                "_id": identifier(),
                "org_id": org_id,
                "name": item["name"],
                "email": item["email"],
                "status": "invited",
                "screening": "pending",
                "version": 0,
                "created_at": now(),
            }
            db.recruitment_students.insert_one(student, session=session)
            invitation, token = new_invitation(
                "college", org, item["email"], student_id=student["_id"]
            )
            db.recruitment_invitations.insert_one(invitation, session=session)
            invitations.append(invitation_result(invitation, token))
            audit(db, user, "student_invited", student["_id"], org_id, session=session)
        db.recruitment_imports.insert_one(
            {
                "_id": batch_id,
                "org_id": org_id,
                "checksum": body.checksum,
                "created": len(invitations),
                "created_by": user_id(user),
                "created_at": now(),
            },
            session=session,
        )
        return {
            "message": f"Created {len(invitations)} placement invitations. Students choose their own permissions. No emails were sent.",
            "created": len(invitations),
            "invitations": invitations,
        }

    return transact(db, create)


class PlacementConsent(Input):
    version: int = Field(strict=True, ge=0)
    action: Literal["update_sharing", "withdraw"]
    share_with_employers: bool = Field(strict=True, default=False)
    confirmed: bool = Field(strict=True, default=False)


@router.put("/students/{student_id}/consent")
def placement_consent(
    student_id: str,
    body: PlacementConsent,
    db=Depends(recruitment_db),
    user=Depends(require_user),
):
    verified(user)

    def update(session):
        student = get_record(db, "recruitment_students", student_id, session)
        if student.get("user_id") != user_id(user):
            raise HTTPException(404, "Placement participation not found.")
        gate_resources(db, ["organization:" + student["org_id"]], session)
        if student.get("version", 0) != body.version or student["status"] != "accepted":
            raise HTTPException(
                409, "Participation changed. Refresh before updating it."
            )
        changes = {
            "share_with_employers": body.share_with_employers,
            "consent_updated_at": now(),
        }
        if body.action == "withdraw":
            if not body.confirmed:
                raise HTTPException(
                    422, "Confirm that you want to leave this college's placements."
                )
            changes.update(
                status="withdrawn", share_with_employers=False, withdrawn_at=now()
            )
            db.recruitment_bookings.update_many(
                {
                    "college_id": student["org_id"],
                    "candidate_email": student["email"],
                    "college_consent": True,
                },
                {
                    "$set": {"college_consent": False, "release_to_college": False},
                    "$inc": {"version": 1},
                },
                session=session,
            )
        db.recruitment_students.update_one(
            {"_id": student_id, "version": body.version},
            {"$set": changes, "$inc": {"version": 1}},
            session=session,
        )
        audit(
            db,
            user,
            "placement_" + body.action,
            student_id,
            student["org_id"],
            session=session,
        )
        return {
            "message": "You left placements. New referrals and college access to your interview progress are stopped. Separately accepted company interviews remain available to you and the company."
            if body.action == "withdraw"
            else "Employer-sharing choice saved. This controls future referrals; companies already invited retain their interview records."
        }

    return transact(db, update)


class TransferRequest(Input):
    recipient_email: EmailStr
    current_password: str = Field(min_length=1, max_length=72)


class TransferAction(Input):
    version: int = Field(strict=True, ge=0)
    action: Literal["accept", "decline", "cancel"]
    current_password: str = Field(default="", max_length=72)


@router.get("/organizations/{org_id}/ownership-transfer")
def ownership_transfer(
    org_id: str, db=Depends(recruitment_db), user=Depends(require_user)
):
    org_access(db, org_id, user)
    row = db.recruitment_ownership_transfers.find_one({"_id": org_id})
    if row and user_id(user) not in {row["from_user_id"], row["to_user_id"]}:
        return {"transfer": None}
    return {"transfer": row}


@router.post("/organizations/{org_id}/ownership-transfer")
def request_transfer(
    org_id: str,
    body: TransferRequest,
    db=Depends(recruitment_db),
    user=Depends(require_user),
):
    if not verify_password(body.current_password, user["hashed_password"]):
        raise HTTPException(400, "Current password is incorrect.")

    def create(session):
        org_access(db, org_id, user, owner=True, session=session)
        actual = db.recruitment_memberships.find_one(
            {"_id": key(org_id, user_id(user)), "active": True, "role": "owner"},
            session=session,
        )
        if not actual:
            raise HTTPException(403, "Only the actual owner can transfer ownership.")
        recipient = db.users.find_one(
            {"email": email(body.recipient_email)}, session=session
        )
        if (
            not recipient
            or not recipient.get("email_verified")
            or recipient["_id"] == user["_id"]
        ):
            raise HTTPException(422, "Choose another teammate with a verified account.")
        member = db.recruitment_memberships.find_one(
            {"_id": key(org_id, str(recipient["_id"])), "active": True}, session=session
        )
        if not member or member.get("role") == "owner":
            raise HTTPException(422, "Invite this person as a teammate first.")
        previous = db.recruitment_ownership_transfers.find_one(
            {"_id": org_id}, session=session
        )
        if (
            previous
            and previous["status"] == "pending"
            and previous["expires_at"] > now()
        ):
            raise HTTPException(
                409, "A handover is already waiting. Cancel it before starting another."
            )
        row = {
            "_id": org_id,
            "from_user_id": user_id(user),
            "to_user_id": str(recipient["_id"]),
            "recipient_email": recipient["email"],
            "status": "pending",
            "version": (previous or {}).get("version", -1) + 1,
            "created_at": now(),
            "expires_at": now() + timedelta(hours=48),
        }
        db.recruitment_ownership_transfers.replace_one(
            {"_id": org_id}, row, upsert=True, session=session
        )
        audit(db, user, "ownership_transfer_requested", org_id, org_id, session=session)
        return {
            "message": "Handover sent. Ownership changes only after the verified teammate accepts within 48 hours."
        }

    return transact(db, create)


@router.post("/organizations/{org_id}/ownership-transfer/respond")
def respond_transfer(
    org_id: str,
    body: TransferAction,
    db=Depends(recruitment_db),
    user=Depends(require_user),
):
    verified(user)
    if body.action == "accept" and not verify_password(
        body.current_password, user["hashed_password"]
    ):
        raise HTTPException(400, "Current password is incorrect.")

    def respond(session):
        org_access(db, org_id, user, session=session)
        gate_resources(db, ["organization:" + org_id], session)
        row = get_record(db, "recruitment_ownership_transfers", org_id, session)
        expected = row["from_user_id"] if body.action == "cancel" else row["to_user_id"]
        if user_id(user) != expected:
            raise HTTPException(403, "Only the named person can take this action.")
        if (
            row["version"] != body.version
            or row["status"] != "pending"
            or row["expires_at"] <= now()
        ):
            raise HTTPException(
                409,
                "Handover changed or expired. Ask the current owner to start again.",
            )
        owner = db.recruitment_memberships.find_one(
            {"_id": key(org_id, row["from_user_id"]), "active": True, "role": "owner"},
            session=session,
        )
        target = db.recruitment_memberships.find_one(
            {"_id": key(org_id, row["to_user_id"]), "active": True}, session=session
        )
        if (
            not owner
            or not target
            or (
                body.action == "accept"
                and email(user["email"]) != row["recipient_email"]
            )
        ):
            raise HTTPException(409, "Team access changed. Start a new handover.")
        if body.action == "accept":
            db.recruitment_memberships.update_one(
                {"_id": owner["_id"]}, {"$set": {"role": "recruiter"}}, session=session
            )
            db.recruitment_memberships.update_one(
                {"_id": target["_id"]}, {"$set": {"role": "owner"}}, session=session
            )
            db.recruitment_organizations.update_one(
                {"_id": org_id}, {"$inc": {"version": 1}}, session=session
            )
        db.recruitment_ownership_transfers.update_one(
            {"_id": org_id, "version": body.version},
            {
                "$set": {
                    "status": {
                        "accept": "accepted",
                        "decline": "declined",
                        "cancel": "cancelled",
                    }[body.action],
                    "updated_at": now(),
                },
                "$inc": {"version": 1},
            },
            session=session,
        )
        audit(
            db,
            user,
            "ownership_transfer_" + body.action,
            org_id,
            org_id,
            session=session,
        )
        return {
            "message": "Ownership updated. The previous owner is now a recruiter."
            if body.action == "accept"
            else "Handover closed. Ownership did not change."
        }

    return transact(db, respond)
