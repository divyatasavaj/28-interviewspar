"""Authenticated human-interview recruitment, backed by transactional MongoDB state."""
from bson.codec_options import CodecOptions
from typing import Literal
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from app.database import get_db
from app.mail import app_url, mail_ready, send_email
from app.recruitment import schemas as schema
from app.recruitment.core import (
    admin, audit, booking_view, email, gate_resources, get_record,
    identifier, invitation_result, key, new_booking, new_invitation, now, org_access,
    require_admin, save_booking, transact, user_id, verified,
)
from app.routes.auth import require_user
from app.recruitment.listing import booking_page, booking_query

router = APIRouter(prefix="/recruitment", tags=["recruitment"])


def recruitment_db(db=Depends(get_db)):
    return db.with_options(codec_options=CodecOptions(tz_aware=True))


def page(collection, query, offset=0, limit=100):
    return list(collection.find(query).sort([("created_at", -1), ("_id", -1)]).skip(offset).limit(limit))


@router.get("/workspace")
def workspace(db=Depends(recruitment_db), user=Depends(require_user)):
    uid = user_id(user)
    memberships = list(db.recruitment_memberships.find({"user_id": uid, "active": True}).limit(100))
    organizations = []
    for member in memberships:
        org = db.recruitment_organizations.find_one({"_id": member["org_id"]})
        if org:
            organizations.append({**org, "access": member["role"]})
    invites = []
    if user.get("email_verified"):
        invites = list(db.recruitment_invitations.find({
            "email": email(user["email"]), "status": "pending", "expires_at": {"$gt": now()},
        }, {"token_hash": 0}).sort("created_at", -1).limit(100))
    own_bookings = page(db.recruitment_bookings, {"$or": [
        {"candidate_user_id": uid}, {"interviewer_id": uid},
    ]}, limit=10)
    active_candidate = db.recruitment_bookings.find_one({"candidate_user_id": uid,
        "status": {"$nin": ["reviewed", "cancelled", "no_show"]}}, {"_id": 1}) is not None
    assigned_interviewer = db.recruitment_bookings.find_one({"interviewer_id": uid}, {"_id": 1}) is not None
    professional = db.recruitment_professionals.find_one({"_id": uid})
    if professional:
        professional.pop("verification_note", None)
        professional.pop("verified_by", None)
    college_memberships = list(db.recruitment_students.find({"user_id": uid}, {"screening_note": 0}).limit(100))
    colleges = {row["_id"]: row["name"] for row in db.recruitment_organizations.find(
        {"_id": {"$in": [row["org_id"] for row in college_memberships]}}, {"name": 1})}
    for row in college_memberships:
        row["college_name"] = colleges.get(row["org_id"], "College placement")
    return {
        "user": {"id": uid, "name": user["name"], "email": user["email"],
                 "email_verified": user.get("email_verified", False), "admin": admin(user)},
        "organizations": organizations, "invitations": invites, "professional": professional,
        "bookings": [booking_view(db, row, user) for row in own_bookings],
        "has_active_candidate_bookings": active_candidate,
        "has_interviewer_bookings": assigned_interviewer,
        "bookings_preview_limit": 10,
        "college_memberships": college_memberships,
        "finance_mode": "test", "live_payments_enabled": False,
    }


@router.get("/directory")
def directory(db=Depends(recruitment_db), user=Depends(require_user)):
    return {"colleges": list(db.recruitment_organizations.find(
        {"kind": "college"}, {"name": 1, "kind": 1, "website": 1, "verification": 1}).limit(200))}


@router.post("/organizations", status_code=201)
def create_organization(body: schema.OrganizationCreate, db=Depends(recruitment_db), user=Depends(require_user)):
    if not body.registration_application:
        verified(user)
    stamp = now()
    org = {"_id": identifier(), **body.model_dump(exclude={"registration_application", "review_message"}),
           "created_at": stamp, "verification": "unverified", "version": 0}
    if body.registration_application:
        org.update(registration_application=True, verification="pending", approval_request={
            "message": body.review_message, "requested_at": stamp, "requested_by": user_id(user),
        })
    def create(session):
        if body.registration_application:
            gate_resources(db, ["organization-registration:" + user_id(user) + ":" + body.kind], session)
            if db.recruitment_organizations.find_one({"kind": body.kind, "verification": "pending",
                    "approval_request.requested_by": user_id(user)}, session=session):
                raise HTTPException(409, "You already have an application of this type awaiting platform review.")
        db.recruitment_organizations.insert_one(org, session=session)
        db.recruitment_memberships.insert_one({
            "_id": key(org["_id"], user_id(user)), "org_id": org["_id"],
            "user_id": user_id(user), "name": user["name"], "email": email(user["email"]),
            "role": "owner", "active": True, "created_at": now(),
        }, session=session)
        audit(db, user, "organization_created", org["_id"], org["_id"], session=session)
        if body.registration_application:
            audit(db, user, "organization_approval_requested", org["_id"], org["_id"], session=session)
        return {**org, "access": "owner"}
    return transact(db, create)


@router.get("/organizations/{org_id}")
def organization(org_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    org, role = org_access(db, org_id, user)
    members = list(db.recruitment_memberships.find({"org_id": org_id, "active": True}, {"_id": 0}).limit(100)) if role in {"owner", "admin"} else []
    pending_query = {"org_id": org_id, "status": "pending"}
    if role not in {"owner", "admin"}:
        pending_query["kind"] = {"$ne": "team"}
    pending = list(db.recruitment_invitations.find(pending_query, {"token_hash": 0}).limit(200)) if role != "viewer" else []
    return {**org, "access": role, "members": members, "pending_invitations": pending}


@router.post("/organizations/{org_id}/team-invitations", status_code=201)
def invite_team(org_id: str, body: schema.TeamInvitation, db=Depends(recruitment_db), user=Depends(require_user)):
    def create(session):
        org, _ = org_access(db, org_id, user, owner=True, session=session)
        if email(body.email) == email(user["email"]):
            raise HTTPException(409, "You already belong to this organization.")
        existing_user = db.users.find_one({"email": email(body.email)}, session=session)
        if existing_user and db.recruitment_memberships.find_one({
            "_id": key(org_id, str(existing_user["_id"])), "active": True,
        }, session=session):
            raise HTTPException(409, "This person already belongs to the organization.")
        invitation, token = new_invitation("team", org, body.email, role=body.role)
        db.recruitment_invitations.insert_one(invitation, session=session)
        audit(db, user, "team_invited", invitation["_id"], org_id, session=session)
        return invitation_result(invitation, token)
    return transact(db, create)


@router.put("/organizations/{org_id}")
def update_organization(org_id: str, body: schema.OrganizationUpdate, db=Depends(recruitment_db), user=Depends(require_user)):
    def update(session):
        org_access(db, org_id, user, owner=True, session=session)
        current = get_record(db, "recruitment_organizations", org_id, session)
        if current["kind"] != body.kind:
            raise HTTPException(422, "Organization type cannot be changed. Create a separate organization instead.")
        if current["version"] != body.version:
            raise HTTPException(409, "Organization changed. Refresh before editing.")
        values = body.model_dump(exclude={"version"})
        # A verified legal profile needs another review after its identity changes.
        identity_changed = any(values[field] != current.get(field, "") for field in values if field != "kind")
        if identity_changed and current["verification"] == "approved":
            values["verification"] = "unverified"
        db.recruitment_organizations.update_one({"_id": org_id, "version": body.version},
            {"$set": {**values, "updated_at": now()}, "$inc": {"version": 1}}, session=session)
        audit(db, user, "organization_updated", org_id, org_id, session=session)
        return {"message": "Organization saved. Existing quotations retain their billing snapshot."}
    return transact(db, update)


@router.delete("/organizations/{org_id}/members/{member_id}")
def remove_member(org_id: str, member_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    def remove(session):
        org_access(db, org_id, user, owner=True, session=session)
        member = get_record(db, "recruitment_memberships", key(org_id, member_id), session)
        if member["role"] == "owner":
            raise HTTPException(409, "The organization owner cannot be removed.")
        db.recruitment_memberships.update_one({"_id": member["_id"]}, {"$set": {"active": False}}, session=session)
        audit(db, user, "member_removed", member["_id"], org_id, session=session)
        return {"message": "Team access removed."}
    return transact(db, remove)


@router.get("/invitations/{invitation_id}")
def invitation_details(invitation_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    verified(user)
    row = get_record(db, "recruitment_invitations", invitation_id)
    if row["email"] != email(user["email"]):
        raise HTTPException(404, "Invitation not found")
    if row["status"] != "pending" or row["expires_at"] <= now():
        raise HTTPException(410, "This invitation is expired or has already been used.")
    row.pop("token_hash", None)
    if row["kind"] == "candidate":
        row["interview"] = booking_view(db, get_record(db, "recruitment_bookings", row["booking_id"]), user)
    return row


@router.post("/invitations/{invitation_id}/accept")
def accept_invitation(invitation_id: str, body: schema.Acceptance, db=Depends(recruitment_db), user=Depends(require_user)):
    verified(user)
    def accept(session):
        row = get_record(db, "recruitment_invitations", invitation_id, session)
        if row["email"] != email(user["email"]):
            raise HTTPException(404, "Invitation not found")
        if body.token and row["token_hash"] != key(body.token):
            raise HTTPException(400, "Invitation link is invalid. Open your current invitation.")
        if row["status"] == "accepted":
            return {"message": "Invitation already accepted."}
        if row["status"] != "pending" or row["expires_at"] <= now():
            raise HTTPException(410, "This invitation is expired or has already been used.")
        gate_resources(db, ["organization:" + row["org_id"]], session)
        org = get_record(db, "recruitment_organizations", row["org_id"], session)
        if org["verification"] == "suspended":
            raise HTTPException(403, "This organization is suspended. Contact platform support.")
        if row["kind"] == "team":
            member_key = key(row["org_id"], user_id(user))
            current = db.recruitment_memberships.find_one({"_id": member_key}, session=session)
            if current and current.get("active"):
                raise HTTPException(409, "You already belong to this organization.")
            db.recruitment_memberships.replace_one({"_id": member_key}, {
                "_id": member_key, "org_id": row["org_id"], "user_id": user_id(user),
                "name": user["name"], "email": email(user["email"]), "role": row["role"],
                "active": True, "created_at": now(),
            }, upsert=True, session=session)
        elif row["kind"] == "candidate":
            if not body.availability or any(window.end <= now() for window in body.availability):
                raise HTTPException(422, "Provide at least one future availability window.")
            booking = get_record(db, "recruitment_bookings", row["booking_id"], session)
            if booking["status"] != "invited":
                raise HTTPException(409, "This interview is no longer awaiting acceptance.")
            booking.update(candidate_user_id=user_id(user), status="awaiting_assignment",
                           consent_at=now(), consent_version="recruitment-v1",
                           availability=[window.model_dump() for window in body.availability])
            save_booking(db, booking, booking["version"], session)
        else:
            student = get_record(db, "recruitment_students", row["student_id"], session)
            student.update(user_id=user_id(user), consent_at=now(), status="accepted",
                           share_with_employers=body.share_with_employers)
            db.recruitment_students.replace_one({"_id": student["_id"]}, student, session=session)
        db.recruitment_invitations.update_one({"_id": row["_id"], "status": "pending"}, {
            "$set": {"status": "accepted", "accepted_at": now(), "accepted_by": user_id(user)},
        }, session=session)
        audit(db, user, "invitation_accepted", row["_id"], row["org_id"], session=session)
        return {"message": "Invitation accepted."}
    return transact(db, accept)


@router.post("/invitations/{invitation_id}/decline")
def decline_invitation(invitation_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    verified(user)
    def decline(session):
        row = get_record(db, "recruitment_invitations", invitation_id, session)
        if row["email"] != email(user["email"]):
            raise HTTPException(404, "Invitation not found")
        if row["status"] != "pending":
            raise HTTPException(409, "This invitation has already been handled.")
        db.recruitment_invitations.update_one({"_id": row["_id"]}, {"$set": {"status": "declined"}}, session=session)
        if row["kind"] == "candidate":
            booking = get_record(db, "recruitment_bookings", row["booking_id"], session)
            booking["status"] = "cancelled"
            save_booking(db, booking, booking["version"], session)
        elif row["kind"] == "college":
            db.recruitment_students.update_one({"_id": row["student_id"]},
                {"$set": {"status": "declined"}, "$inc": {"version": 1}}, session=session)
        audit(db, user, "invitation_declined", row["_id"], row["org_id"], session=session)
        return {"message": "Invitation declined."}
    return transact(db, decline)


@router.post("/invitations/{invitation_id}/renew")
def renew_invitation(invitation_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    def renew(session):
        row = get_record(db, "recruitment_invitations", invitation_id, session)
        org, _ = org_access(db, row["org_id"], user, write=True, owner=row["kind"] == "team", session=session)
        if row["status"] != "pending":
            raise HTTPException(409, "Only pending invitations can be renewed.")
        replacement, token = new_invitation(row["kind"], org, row["email"])
        row.update(token_hash=replacement["token_hash"], expires_at=replacement["expires_at"])
        db.recruitment_invitations.replace_one({"_id": row["_id"]}, row, session=session)
        audit(db, user, "invitation_renewed", row["_id"], org["_id"], session=session)
        return invitation_result(row, token)
    return transact(db, renew)


@router.post("/invitations/{invitation_id}/send")
def send_invitation(invitation_id: str, background: BackgroundTasks, db=Depends(recruitment_db), user=Depends(require_user)):
    row = get_record(db, "recruitment_invitations", invitation_id)
    org_access(db, row["org_id"], user, write=True, owner=row["kind"] == "team")
    if not mail_ready():
        raise HTTPException(503, "Email is unavailable. Renew the invitation to copy a private delivery link.")
    # Renew before sending so plaintext tokens never need to be stored.
    result = renew_invitation(invitation_id, db, user)
    def deliver():
        try:
            send_email(row["email"], f"InterviewSpar invitation from {row['org_name']}",
                       f"Review your invitation after signing in with this email.\n{app_url(result['path'])}")
            db.recruitment_invitations.update_one({"_id": invitation_id}, {"$set": {"email_sent_at": now()}})
        except Exception:
            db.recruitment_invitations.update_one({"_id": invitation_id}, {"$set": {"email_delivery_failed_at": now()}})
    background.add_task(deliver)
    return {"message": "Email delivery requested. The invitation is also available in the recipient's recruitment inbox."}


@router.get("/organizations/{org_id}/openings")
def openings(org_id: str, offset: int = Query(0, ge=0, le=1000000),
             limit: int = Query(25, ge=1, le=100), q: str = Query("", max_length=120),
             status: Literal["all", "open", "closed"] = "all",
             db=Depends(recruitment_db), user=Depends(require_user)):
    org_access(db, org_id, user)
    query = {"org_id": org_id}
    if status != "all":
        query["status"] = status
    if q.strip():
        import re
        query["title"] = {"$regex": re.escape(q.strip()), "$options": "i"}
    items = page(db.recruitment_openings, query, offset, limit)
    total = db.recruitment_openings.count_documents(query)
    return {"items": items, "total": total, "offset": offset, "limit": limit, "has_more": offset + len(items) < total}


@router.post("/organizations/{org_id}/openings", status_code=201)
def create_opening(org_id: str, body: schema.Opening, db=Depends(recruitment_db), user=Depends(require_user)):
    def create(session):
        org_access(db, org_id, user, write=True, kind="company", session=session, approved=True)
        if body.partner_college_ids:
            raise HTTPException(422, "Create the opening first, then send an interview request from Partners. Both organizations must accept before students can be referred.")
        row = {"_id": identifier(), "org_id": org_id, **body.model_dump(), "status": "open",
               "version": 0, "created_at": now()}
        db.recruitment_openings.insert_one(row, session=session)
        audit(db, user, "opening_created", row["_id"], org_id, session=session)
        return row
    return transact(db, create)


@router.post("/openings/{job_id}/close")
def close_opening(job_id: str, body: schema.QuoteApproval, db=Depends(recruitment_db), user=Depends(require_user)):
    def close(session):
        job = get_record(db, "recruitment_openings", job_id, session)
        org_access(db, job["org_id"], user, write=True, session=session)
        result = db.recruitment_openings.update_one({"_id": job_id, "version": body.version},
                  {"$set": {"status": "closed"}, "$inc": {"version": 1}}, session=session)
        if not result.modified_count:
            raise HTTPException(409, "Opening changed. Refresh before closing.")
        audit(db, user, "opening_closed", job_id, job["org_id"], session=session)
        return {"message": "Opening closed. Existing interviews are retained."}
    return transact(db, close)


@router.put("/openings/{job_id}")
def update_opening(job_id: str, body: schema.OpeningUpdate, db=Depends(recruitment_db), user=Depends(require_user)):
    def update(session):
        job = get_record(db, "recruitment_openings", job_id, session)
        org_access(db, job["org_id"], user, write=True, session=session, approved=True)
        if job["status"] != "open":
            raise HTTPException(409, "This opening is closed. Create a new opening for future candidates.")
        if set(body.partner_college_ids) != set(job.get("partner_college_ids", [])):
            raise HTTPException(422, "Manage college access through accepted interview requests in Partners.")
        result = db.recruitment_openings.update_one({"_id": job_id, "version": body.version},
            {"$set": {**body.model_dump(exclude={"version"}), "updated_at": now()}, "$inc": {"version": 1}}, session=session)
        if not result.modified_count:
            raise HTTPException(409, "Opening changed. Refresh before editing.")
        audit(db, user, "opening_updated", job_id, job["org_id"], session=session)
        return {"message": "Opening saved for future invitations. Existing interview requirements stay unchanged."}
    return transact(db, update)


@router.post("/openings/{job_id}/candidates", status_code=201)
def invite_candidates(job_id: str, body: schema.CandidateImport, db=Depends(recruitment_db), user=Depends(require_user)):
    identities = [(email(item.email), item.round_label.casefold()) for item in body.candidates]
    if len(set(identities)) != len(identities):
        raise HTTPException(422, "Remove duplicate email/round rows before importing.")
    def create(session):
        job = get_record(db, "recruitment_openings", job_id, session)
        org_access(db, job["org_id"], user, write=True, session=session, approved=True)
        return {"invitations": [new_booking(db, job, candidate, user, session) for candidate in body.candidates]}
    return transact(db, create)


@router.get("/organizations/{org_id}/bookings")
def organization_bookings(org_id: str, offset: int = Query(0, ge=0, le=1000000),
        limit: int = Query(25, ge=1, le=100), q: str = Query("", max_length=120),
        status: Literal["all", "invited", "awaiting_assignment", "offered", "declined", "scheduled", "in_progress", "correction_requested", "evaluated", "reviewed", "cancelled", "no_show"] = "all",
        sort: Literal["upcoming", "newest"] = "upcoming",
        db=Depends(recruitment_db), user=Depends(require_user)):
    org_access(db, org_id, user)
    return booking_page(db, booking_query({"org_id": org_id}, status, q), user, offset, limit, sort)


@router.get("/my-bookings")
def my_bookings(role: Literal["candidate", "interviewer"] = "candidate",
        offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100),
        q: str = Query("", max_length=120),
        status: Literal["all", "invited", "awaiting_assignment", "offered", "declined", "scheduled", "in_progress", "correction_requested", "evaluated", "reviewed", "cancelled", "no_show"] = "all",
        sort: Literal["upcoming", "newest"] = "upcoming",
        db=Depends(recruitment_db), user=Depends(require_user)):
    scope = {"candidate_user_id" if role == "candidate" else "interviewer_id": user_id(user)}
    return booking_page(db, booking_query(scope, status, q), user, offset, limit, sort)


@router.get("/bookings/{booking_id}")
def booking_details(booking_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    return booking_view(db, get_record(db, "recruitment_bookings", booking_id), user)


@router.post("/professional")
def apply_professional(body: schema.Professional, db=Depends(recruitment_db), user=Depends(require_user)):
    def apply(session):
        uid = user_id(user)
        gate_resources(db, ["interviewer:" + uid], session)
        current = db.recruitment_professionals.find_one({"_id": uid}, session=session)
        if current and db.recruitment_bookings.find_one({
            "interviewer_id": uid, "status": {"$in": ["offered", "scheduled", "in_progress", "correction_requested"]},
        }, session=session):
            raise HTTPException(409, "Keep the verified profile while assignments are active. You can update availability separately.")
        value = {"_id": uid, **body.model_dump(), "name": user["name"], "email": email(user["email"]),
                 "status": "pending", "created_at": current["created_at"] if current else now()}
        db.recruitment_professionals.replace_one({"_id": uid}, value, upsert=True, session=session)
        audit(db, user, "professional_applied", uid, session=session)
        return {"message": "Application saved for manual verification.", "status": "pending"}
    return transact(db, apply)


@router.put("/professional/availability")
def save_availability(body: schema.Availability, db=Depends(recruitment_db), user=Depends(require_user)):
    def update(session):
        uid = user_id(user)
        gate_resources(db, ["interviewer:" + uid], session)
        get_record(db, "recruitment_professionals", uid, session)
        windows = [window.model_dump() for window in body.availability]
        bookings = db.recruitment_bookings.find({"interviewer_id": uid,
            "status": {"$in": ["offered", "scheduled", "in_progress"]}}, session=session)
        for booking in bookings:
            if booking["end"] > now() and not any(window["start"] <= booking["start"] and window["end"] >= booking["end"] for window in windows):
                raise HTTPException(409, "New availability must retain existing appointments. Reschedule or cancel them first.")
        db.recruitment_professionals.update_one({"_id": uid}, {"$set": {"availability": windows}}, session=session)
        audit(db, user, "availability_updated", uid, session=session)
        return {"message": "Availability updated."}
    return transact(db, update)


@router.get("/professionals")
def professionals(org_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    org_access(db, org_id, user, kind="company")
    from app.recruitment.opportunities import preferred_interviewer_ids
    preferred = preferred_interviewer_ids(db, org_id)
    items = list(db.recruitment_professionals.find({"status": "approved"}, {
        "name": 1, "headline": 1, "experience_years": 1, "expertise": 1, "availability": 1,
    }).limit(200))
    for row in items:
        row["preferred"] = row["_id"] in preferred
    items.sort(key=lambda row: (not row["preferred"], row.get("name", "").casefold()))
    return {"items": items}


@router.post("/professionals/{professional_id}/verification")
def verify_professional(professional_id: str, body: schema.Verification, db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    if professional_id == user_id(user):
        raise HTTPException(403, "Another administrator must verify your application.")
    def verify(session):
        gate_resources(db, ["interviewer:" + professional_id], session)
        professional = get_record(db, "recruitment_professionals", professional_id, session)
        if body.status == "approved":
            from bson import ObjectId
            owner = db.users.find_one({"_id": ObjectId(professional_id)}, session=session)
            if not owner or not owner.get("email_verified"):
                raise HTTPException(409, "The applicant must verify their email before approval.")
        db.recruitment_professionals.update_one({"_id": professional_id}, {"$set": {
            "status": body.status, "verification_note": body.note,
            "verified_by": user_id(user), "verified_at": now(),
        }}, session=session)
        audit(db, user, "professional_" + body.status, professional["_id"], details={"note": body.note}, session=session)
        return {"message": "Verification decision saved."}
    return transact(db, verify)


@router.get("/organizations/{org_id}/students")
def students(org_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    org_access(db, org_id, user, kind="college")
    return {"items": page(db.recruitment_students, {"org_id": org_id})}


@router.post("/organizations/{org_id}/students", status_code=201)
def invite_student(org_id: str, body: schema.Student, db=Depends(recruitment_db), user=Depends(require_user)):
    def invite(session):
        org, _ = org_access(db, org_id, user, write=True, kind="college", session=session, approved=True)
        row = {"_id": identifier(), "org_id": org_id, "email": email(body.email), "name": body.name,
               "status": "invited", "screening": "pending", "version": 0, "created_at": now()}
        db.recruitment_students.insert_one(row, session=session)
        invitation, token = new_invitation("college", org, body.email, student_id=row["_id"])
        db.recruitment_invitations.insert_one(invitation, session=session)
        audit(db, user, "student_invited", row["_id"], org_id, session=session)
        return invitation_result(invitation, token)
    return transact(db, invite)


@router.post("/students/{student_id}/screening")
def screening(student_id: str, body: schema.Screening, db=Depends(recruitment_db), user=Depends(require_user)):
    def screen(session):
        student = get_record(db, "recruitment_students", student_id, session)
        org_access(db, student["org_id"], user, write=True, kind="college", session=session)
        if student["status"] != "accepted":
            raise HTTPException(409, "The student must accept the placement invitation first.")
        result = db.recruitment_students.update_one({"_id": student_id, "version": body.version}, {
            "$set": {"screening": body.outcome, "screening_note": body.note}, "$inc": {"version": 1},
        }, session=session)
        if not result.modified_count:
            raise HTTPException(409, "Screening changed. Refresh before retrying.")
        audit(db, user, "screening_saved", student_id, student["org_id"], session=session)
        return {"message": "Screening saved."}
    return transact(db, screen)


@router.get("/organizations/{org_id}/partner-openings")
def partner_openings(org_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    org_access(db, org_id, user, kind="college")
    from app.recruitment.partnerships import require_collaboration
    items = []
    for job in page(db.recruitment_openings, {"partner_college_ids": org_id, "status": "open"}):
        try:
            require_collaboration(db, job, org_id)
        except HTTPException as error:
            if error.status_code in {404, 409}:
                continue
            raise
        items.append(job)
    return {"items": items}


@router.post("/openings/{job_id}/referrals", status_code=201)
def refer_student(job_id: str, body: schema.Referral, db=Depends(recruitment_db), user=Depends(require_user)):
    def refer(session):
        student = get_record(db, "recruitment_students", body.student_id, session)
        org_access(db, student["org_id"], user, write=True, kind="college", session=session, approved=True)
        job = get_record(db, "recruitment_openings", job_id, session)
        from app.recruitment.partnerships import require_collaboration
        require_collaboration(db, job, student["org_id"], session)
        if student.get("screening") != "passed" or not student.get("share_with_employers") or student["status"] != "accepted":
            raise HTTPException(409, "Referral needs accepted placement consent, employer-sharing consent, and passed screening.")
        candidate = schema.Candidate(name=student["name"], email=student["email"], round_label=body.round_label)
        result = new_booking(db, job, candidate, user, session, student["org_id"], True)
        # The college can initiate a referral but does not receive the candidate's private link.
        return {"message": "Candidate referred. Their company invitation is available in their recruitment inbox.",
                "booking_id": result["booking_id"]}
    return transact(db, refer)


@router.get("/organizations/{org_id}/placement-progress")
def placement_progress(org_id: str, student_id: str | None = None,
        offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100),
        q: str = Query("", max_length=120), status: Literal["all", "invited", "awaiting_assignment", "offered", "declined", "scheduled", "in_progress", "correction_requested", "evaluated", "reviewed", "cancelled", "no_show"] = "all",
        sort: Literal["upcoming", "newest"] = "newest",
        db=Depends(recruitment_db), user=Depends(require_user)):
    org_access(db, org_id, user, kind="college")
    scope = {"college_id": org_id, "college_consent": True}
    if student_id:
        student = get_record(db, "recruitment_students", student_id)
        if student["org_id"] != org_id:
            raise HTTPException(404, "Student not found in this college.")
        scope["candidate_email"] = student["email"]
    return booking_page(db, booking_query(scope, status, q), user, offset, limit, sort)


@router.get("/admin/bookings")
def admin_bookings(offset: int = Query(0, ge=0, le=1000000),
        limit: int = Query(25, ge=1, le=100), q: str = Query("", max_length=120),
        status: Literal["all", "invited", "awaiting_assignment", "offered", "declined", "scheduled", "in_progress", "correction_requested", "evaluated", "reviewed", "cancelled", "no_show"] = "all",
        sort: Literal["upcoming", "newest"] = "upcoming",
        db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    return booking_page(db, booking_query({}, status, q), user, offset, limit, sort)


@router.get("/admin")
def administration(db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    return {
        "organizations": page(db.recruitment_organizations, {}),
        "professionals": page(db.recruitment_professionals, {}),
        "cases": page(db.recruitment_cases, {}),
        "policies": page(db.recruitment_pricing, {}),
        "bookings": [booking_view(db, row, user) for row in page(db.recruitment_bookings, {})],
    }


@router.get("/pricing")
def pricing(db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    return {"items": page(db.recruitment_pricing, {})}


@router.post("/organizations/{org_id}/verification")
def verify_organization(org_id: str, body: schema.OrganizationReview, db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    def verify(session):
        gate_resources(db, ["organization:" + org_id], session)
        org = get_record(db, "recruitment_organizations", org_id, session)
        if body.status == "approved" and db.recruitment_memberships.find_one({"org_id": org_id, "user_id": user_id(user), "active": True}, session=session):
            raise HTTPException(403, "Another administrator must approve an organization you belong to.")
        if org.get("version", 0) != body.version:
            raise HTTPException(409, "The organization changed. Refresh before recording a review.")
        result = db.recruitment_organizations.update_one({"_id": org_id, "version": body.version}, {"$set": {
            "verification": body.status, "verification_note": body.note,
            "verified_by": user_id(user), "verified_at": now()}, "$inc": {"version": 1}}, session=session)
        if not result.modified_count:
            raise HTTPException(409, "The organization changed. Refresh before recording a review.")
        audit(db, user, "organization_" + body.status, org_id, org_id, {"note": body.note}, session)
        return {"message": "Organization verification saved."}
    return transact(db, verify)


@router.get("/organizations/{org_id}/audit")
def organization_audit(org_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    _, role = org_access(db, org_id, user)
    rows = page(db.recruitment_audit, {"org_id": org_id})
    if role != "admin":
        for row in rows:
            if row["event"].startswith("test_payout"):
                row["details"] = {"booking_id": row["details"].get("booking_id")}
            elif role == "viewer" and row["event"].startswith("test_"):
                row["details"] = {}
    return {"items": rows}


@router.get("/audit")
def platform_audit(offset: int = Query(0, ge=0, le=10000), db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    return {"items": page(db.recruitment_audit, {}, offset)}
