"""Authorization, transactions, snapshots, and participant-specific projections."""
from datetime import datetime, timezone
from hashlib import sha256
from secrets import token_urlsafe
from uuid import uuid4

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError, OperationFailure
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern


def now():
    return datetime.now(timezone.utc)


def identifier():
    return uuid4().hex


def user_id(user):
    return str(user["_id"])


def key(*parts):
    return sha256(":".join(parts).encode()).hexdigest()


def email(value):
    return str(value).strip().lower()


def admin(user):
    return user.get("recruitment_admin") is True


def require_admin(user):
    if not admin(user):
        raise HTTPException(403, "Platform administrator access required")


def verified(user):
    if not user.get("email_verified"):
        raise HTTPException(403, "Verify your email before using this recruitment action.")


def transact(db, action):
    try:
        with db.client.start_session() as session:
            return session.with_transaction(
                action, read_concern=ReadConcern("snapshot"),
                write_concern=WriteConcern("majority"),
            )
    except DuplicateKeyError as error:
        raise HTTPException(409, "This record already exists. Refresh to use the saved record.") from error
    except OperationFailure as error:
        if error.code in {20, 76, 303}:
            raise HTTPException(503, "Recruitment writes need MongoDB Atlas or a replica set. Personal practice is still available.") from error
        raise


def get_record(db, collection, record_id, session=None):
    record = db[collection].find_one({"_id": record_id}, session=session)
    if record is None:
        raise HTTPException(404, "Record not found")
    return record


def org_access(db, org_id, user, write=False, owner=False, kind=None, session=None, approved=False):
    if session is not None and (write or owner):
        gate_resources(db, ["organization:" + org_id], session)
    org = get_record(db, "recruitment_organizations", org_id, session)
    if org.get("verification") == "suspended" and (write or owner) and not admin(user):
        raise HTTPException(403, "This organization is suspended. Contact platform support.")
    member = db.recruitment_memberships.find_one({
        "_id": key(org_id, user_id(user)), "active": True,
    }, session=session)
    role = member["role"] if member else None
    if not admin(user) and (role is None or (owner and role != "owner")
                            or (write and role not in {"owner", "recruiter"})):
        raise HTTPException(404, "Organization not found or permission unavailable")
    if write or owner:
        verified(user)
    if kind and org["kind"] != kind:
        raise HTTPException(400, f"This action requires a {kind} organization")
    if approved and org.get("verification") != "approved":
        raise HTTPException(409, "Request platform approval and wait for an administrator's decision before starting this work.")
    return org, "admin" if admin(user) else role


def audit(db, user, event, entity_id, org_id=None, details=None, session=None):
    db.recruitment_audit.insert_one({
        "_id": identifier(), "actor_id": user_id(user), "event": event,
        "entity_id": entity_id, "org_id": org_id, "created_at": now(),
        "details": details or {},
    }, session=session)
    # The event and its participant updates commit together; email is sent later.
    from app.recruitment.notifications import notify_event
    notify_event(db, user, event, entity_id, session, details=details)


def gate_resources(db, resources, session):
    # Every writer affecting a participant's calendar uses the same revision gate.
    # Concurrent MongoDB transactions retry on a shared document write conflict.
    for resource in sorted(set(resources)):
        db.recruitment_resources.update_one(
            {"_id": resource}, {"$inc": {"revision": 1}}, upsert=True, session=session)


def booking_resources(booking, interviewer_id=None):
    resources = ["candidate:" + booking["candidate_email"]]
    for value in (booking.get("interviewer_id"), interviewer_id):
        if value:
            resources.append("interviewer:" + value)
    return resources


def save_booking(db, booking, expected_version, session):
    if booking["version"] != expected_version:
        raise HTTPException(409, "This interview changed. Refresh before retrying.")
    booking["version"] += 1
    booking["updated_at"] = now()
    result = db.recruitment_bookings.replace_one(
            {"_id": booking["_id"], "version": expected_version}, booking, session=session)
    if result.modified_count != 1:
        raise HTTPException(409, "This interview changed. Refresh before retrying.")


def role_for_booking(db, booking, user, session=None):
    uid = user_id(user)
    if booking.get("candidate_user_id") == uid:
        return "candidate"
    if booking.get("candidate_user_id") is None and user.get("email_verified") and booking["candidate_email"] == email(user["email"]):
        return "invitee"
    if booking.get("interviewer_id") == uid:
        return "interviewer"
    if admin(user):
        return "admin"
    membership = db.recruitment_memberships.find_one({
        "_id": key(booking["org_id"], uid), "active": True,
    }, session=session)
    if membership:
        return membership["role"]
    college_id = booking.get("college_id")
    if college_id and booking.get("college_consent"):
        college_member = db.recruitment_memberships.find_one({
            "_id": key(college_id, uid), "active": True,
        }, session=session)
        if college_member:
            return "college"
    raise HTTPException(404, "Interview not found")


def require_booking_staff(db, booking, user, owner=False, session=None):
    if user_id(user) in {booking.get("candidate_user_id"), booking.get("interviewer_id")}:
        raise HTTPException(403, "Another hiring team member must manage your interview's company review and approvals.")
    return org_access(db, booking["org_id"], user, write=True, owner=owner, session=session)


def disclosed_decision(booking):
    """Keep the outcome paired with the evidence the company actually released."""
    if "released_decision" in booking:
        return booking["released_decision"]
    # Preserve proven pre-release outcomes from older records. A later decision
    # cannot be inferred to belong to an earlier disclosure.
    released = booking.get("released_evaluation")
    current = booking.get("evaluation")
    decision_at, released_at = booking.get("decision_at"), booking.get("released_at")
    if (released and current and released["revision"] == current["revision"]
            and decision_at and released_at and decision_at <= released_at):
        return booking.get("decision", "pending")
    return "pending"


def booking_view(db, booking, user, session=None):
    role = role_for_booking(db, booking, user, session)
    fields = ["_id", "org_id", "org_name", "job_id", "job_snapshot", "round_label",
              "candidate_name", "status", "version", "created_at", "updated_at",
              "start", "end", "interviewer_id", "interviewer_name", "candidate_joined_at",
              "interviewer_joined_at", "college_id", "quote_id", "decision",
              "cancellation_note", "no_show_note", "decline_note"]
    output = {field: booking.get(field) for field in fields}
    output["access"] = role
    if role in {"owner", "recruiter", "viewer", "admin", "candidate", "invitee"}:
        output["candidate_email"] = booking["candidate_email"]
    if role in {"owner", "recruiter", "viewer", "admin", "candidate", "invitee"}:
        output["availability"] = booking.get("availability", [])
    if role in {"owner", "recruiter", "viewer", "admin", "interviewer"}:
        output["allocation_id"] = booking.get("allocation_id")
        output["allocation_snapshot"] = booking.get("allocation_snapshot")
        output["evaluation"] = booking.get("evaluation")
        output["correction_note"] = booking.get("correction_note")
        output["evaluation_history"] = booking.get("evaluation_history", [])
    else:
        output["evaluation"] = (booking.get("released_evaluation")
                                if role != "college" or booking.get("release_to_college") else None)
        output["decision"] = disclosed_decision(booking) if output["evaluation"] else "pending"
    output["feedback_released"] = bool(booking.get("released_evaluation") and (role != "college" or booking.get("release_to_college")))
    output["calendar_available"] = bool(role in {"owner", "recruiter", "viewer", "admin", "candidate", "interviewer"}
        and booking.get("start") and booking.get("end")
        and (booking["status"] in {"scheduled", "in_progress", "evaluated", "reviewed", "correction_requested", "no_show"}
             or (booking["status"] == "cancelled" and booking.get("accepted_at"))))
    if role in {"owner", "recruiter", "viewer", "admin"}:
        released_revision = (booking.get("released_evaluation") or {}).get("revision")
        output["released_evaluation_revision"] = released_revision
        output["release_to_college"] = bool(booking.get("release_to_college"))
        output["feedback_up_to_date"] = bool(released_revision
            and released_revision == (booking.get("evaluation") or {}).get("revision")
            and booking.get("decision", "pending") == disclosed_decision(booking))
    if role in {"owner", "recruiter", "viewer", "admin"} or (role in {"candidate", "interviewer"} and booking["status"] in {"scheduled", "in_progress", "evaluated", "reviewed", "correction_requested"}):
        output["meeting_url"] = booking.get("meeting_url")
    quote = db.recruitment_quotes.find_one({"_id": booking.get("quote_id")}, session=session) if booking.get("quote_id") else None
    if quote and role in {"owner", "recruiter", "admin", "interviewer"}:
        output["quote"] = quote_view(quote, role)
        finance = booking.get("finance", {})
        financial_fields = (("collection_status", "collected_minor", "refunded_minor", "payout_status", "paid_out_minor")
                            if role == "admin" else ("payout_status", "paid_out_minor")
                            if role == "interviewer" else ("collection_status", "collected_minor", "refunded_minor"))
        output["finance"] = {name: finance.get(name) for name in financial_fields}
    return output


def quote_view(quote, role):
    if role not in {"owner", "recruiter", "interviewer", "admin"}:
        raise HTTPException(403, "Quotation access is unavailable for this participant.")
    common = ["_id", "booking_id", "policy_id", "mode", "currency", "currency_decimals",
              "approved_at", "created_at", "base_fee_minor", "tax_notes", "service_code"]
    if role == "admin":
        financial = ["company_fee_minor", "company_tax_minor", "company_total_minor", "commission_minor",
                     "interviewer_tax_minor", "withholding_minor", "interviewer_net_minor"]
        return {**{field: quote.get(field) for field in common + financial}, "audience": "admin"}
    common = [field for field in common if field not in {"policy_id", "base_fee_minor", "tax_notes"}]
    output = {field: quote.get(field) for field in common}
    reviewed = (quote.get("policy_snapshot") or {}).get("tax_applicability_reviewed", False)
    output["tax_notes"] = ("Tax treatment review recorded for this test quotation." if reviewed
                           else "Tax treatment is pending review. This test quotation is not a tax invoice.")
    if role == "interviewer":
        fields = ["interviewer_tax_minor", "withholding_minor", "interviewer_net_minor"]
        output.update({field: quote.get(field) for field in fields})
        output["interviewer_compensation_minor"] = sum(quote[field] for field in fields)
        output["audience"] = "interviewer"
    else:
        output.update({field: quote.get(field) for field in ["company_tax_minor", "company_total_minor"]})
        output["company_subtotal_minor"] = quote["company_total_minor"] - quote["company_tax_minor"]
        output["audience"] = "company"
    return output


def new_invitation(kind, org, recipient, **target):
    token = token_urlsafe(32)
    from datetime import timedelta
    return {
        "_id": identifier(), "kind": kind, "org_id": org["_id"], "org_name": org["name"],
        "email": email(recipient), "token_hash": key(token), "status": "pending",
        "expires_at": now() + timedelta(days=7), "created_at": now(), **target,
    }, token


def invitation_result(invitation, token):
    return {"id": invitation["_id"], "path": f"/recruitment?invite={invitation['_id']}#token={token}",
            "expires_at": invitation["expires_at"], "delivery": "manual",
            "message": "Invitation saved. Share this private link with its recipient."}


def new_booking(db, job, candidate, user, session, college_id=None, college_consent=False):
    org = get_record(db, "recruitment_organizations", job["org_id"], session)
    if job["status"] != "open":
        raise HTTPException(409, "This opening is closed")
    job_snapshot = {field: job[field] for field in (
        "title", "domain", "experience", "skills", "description", "instructions", "criteria")}
    booking = {
        "_id": identifier(), "org_id": org["_id"], "org_name": org["name"],
        "job_id": job["_id"], "job_snapshot": job_snapshot,
        "candidate_email": email(candidate.email), "candidate_name": candidate.name,
        "round_label": candidate.round_label, "round_key": candidate.round_label.casefold(),
        "candidate_user_id": None, "status": "invited", "version": 0,
        "availability": [], "decision": "pending", "created_at": now(), "updated_at": now(),
        "college_id": college_id, "college_consent": college_consent,
        "finance": {"collection_status": "pending", "collected_minor": 0,
                    "refunded_minor": 0, "payout_status": "not_earned", "paid_out_minor": 0},
    }
    db.recruitment_bookings.insert_one(booking, session=session)
    invitation, token = new_invitation("candidate", org, candidate.email, booking_id=booking["_id"])
    db.recruitment_invitations.insert_one(invitation, session=session)
    audit(db, user, "candidate_invited", booking["_id"], org["_id"], session=session)
    return {"booking_id": booking["_id"], **invitation_result(invitation, token)}
