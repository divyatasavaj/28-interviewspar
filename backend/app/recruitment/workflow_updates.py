"""Scoped request alerts, action counts and idempotent reminder generation."""

from datetime import timedelta
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from app.recruitment.core import admin, key, now, require_admin, transact, user_id
from app.recruitment.schemas import Input
from app.routes.auth import require_user
from app.routes.recruitment import recruitment_db

router = APIRouter(prefix="/recruitment", tags=["workflow updates"])
DEFAULTS = {
    "response_days": 7,
    "reminders_enabled": True,
    "reminder_after_hours": 48,
    "reminder_repeat_hours": 48,
}


def workflow_policy(db, session=None):
    row = (
        db.recruitment_workflow_policy.find_one({"_id": "current"}, session=session)
        or {}
    )
    return {**DEFAULTS, **row, "version": row.get("version", 0)}


class WorkflowPolicy(Input):
    version: int = Field(strict=True, ge=0)
    response_days: int = Field(strict=True, ge=1, le=90)
    reminders_enabled: bool = Field(strict=True)
    reminder_after_hours: int = Field(strict=True, ge=1, le=720)
    reminder_repeat_hours: int = Field(strict=True, ge=12, le=720)


@router.get("/workflow-policy")
def get_policy(db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    return workflow_policy(db)


@router.put("/workflow-policy")
def save_policy(
    body: WorkflowPolicy, db=Depends(recruitment_db), user=Depends(require_user)
):
    require_admin(user)

    def save(session):
        from app.recruitment.core import gate_resources, audit

        gate_resources(db, ["workflow-policy"], session)
        current = workflow_policy(db, session)
        if current["version"] != body.version:
            raise HTTPException(
                409, "Reminder settings changed. Refresh before saving."
            )
        values = {
            **body.model_dump(),
            "_id": "current",
            "version": body.version + 1,
            "updated_at": now(),
            "updated_by": user_id(user),
        }
        db.recruitment_workflow_policy.replace_one(
            {"_id": "current"}, values, upsert=True, session=session
        )
        audit(db, user, "workflow_policy_updated", "current", session=session)
        return {
            "message": "Request timing and reminders saved. These are response targets; they never accept or reject a request automatically."
        }

    return transact(db, save)


def org_path(org_id, section="partners", **filters):
    return "/recruitment?" + urlencode(
        {"view": "organizations", "org": org_id, "section": section, **filters}
    )


def timing(row, policy, stamp=None):
    stamp = stamp or now()
    created = row.get("created_at", stamp)
    due = row.get("response_due_at") or created + timedelta(
        days=policy["response_days"]
    )
    return {
        "response_due_at": due,
        "overdue": row.get("status") == "pending" and due < stamp,
        "waiting_help": "Ask the other team for an update, or end the request and start again. No response is assumed."
        if due < stamp
        else "Waiting for the other team's reply. You can end a pending request if plans change.",
    }


def _members(db, org_ids, session=None, owners=False):
    query = {
        "org_id": {"$in": org_ids},
        "active": True,
        "role": {"$in": ["owner"] if owners else ["owner", "recruiter"]},
    }
    return list(db.recruitment_memberships.find(query, session=session))


def write_notice(
    db,
    recipient,
    actor_id,
    event,
    entity_type,
    entity,
    title,
    message,
    scope,
    path,
    session=None,
    suffix="",
):
    if recipient == actor_id:
        return
    from app.recruitment.notifications import account_for

    account = account_for(db, recipient, session) or {}
    if not account:
        return
    stamp = now()
    db.recruitment_notifications.update_one(
        {
            "_id": key(
                entity_type,
                str(entity["_id"]),
                str(entity.get("version", 0)),
                event,
                recipient,
                suffix,
            )
        },
        {
            "$setOnInsert": {
                "user_id": recipient,
                "entity_type": entity_type,
                "entity_id": entity["_id"],
                "scope": scope,
                "path": path,
                "event": event,
                "title": title,
                "message": message,
                "created_at": stamp,
                "read_at": None,
                "email_state": "pending"
                if account.get("email_verified") is True
                and account.get("recruitment_email_updates") is True
                else "suppressed",
                "attempts": 0,
                "next_attempt_at": stamp,
            }
        },
        upsert=True,
        session=session,
    )


def workflow_event(db, actor, event, entity_id, session=None):
    recipients, entity, entity_type = [], None, None
    if event.startswith(("partnership_", "collaboration_")):
        entity_type = (
            "partnership" if event.startswith("partnership_") else "collaboration"
        )
        entity = db["recruitment_" + entity_type + "s"].find_one(
            {"_id": entity_id}, session=session
        )
        if entity:
            for member in _members(db, entity["organization_ids"], session):
                recipients.append(
                    (
                        member["user_id"],
                        {"org_id": member["org_id"]},
                        org_path(member["org_id"]),
                    )
                )
        title = (
            "Partnership request updated"
            if entity_type == "partnership"
            else "College interview request updated"
        )
    elif event.startswith("interviewer_application_"):
        entity_type = "application"
        entity = db.recruitment_interviewer_applications.find_one(
            {"_id": entity_id}, session=session
        )
        if entity:
            recipients = [
                (
                    member["user_id"],
                    {"org_id": entity["org_id"]},
                    org_path(entity["org_id"], "interviewers"),
                )
                for member in _members(db, [entity["org_id"]], session)
            ]
            recipients.append(
                (
                    entity["interviewer_id"],
                    {"self": entity["interviewer_id"]},
                    "/recruitment?view=professional&section=opportunities",
                )
            )
        title = "Interview work allocated" if event == "interviewer_application_accepted" else "Interviewer application updated"
    elif event.startswith("ownership_transfer_"):
        entity_type = "ownership_transfer"
        entity = db.recruitment_ownership_transfers.find_one(
            {"_id": entity_id}, session=session
        )
        if entity:
            recipients = [
                (
                    uid,
                    {"org_id": entity_id, "participant": uid},
                    org_path(entity_id, "settings"),
                )
                for uid in (entity["from_user_id"], entity["to_user_id"])
            ]
        title = "Organization ownership handover"
    elif event == "organization_approval_requested" or event in {
        "organization_approved",
        "organization_rejected",
        "organization_suspended",
    }:
        entity_type = "organization"
        entity = db.recruitment_organizations.find_one(
            {"_id": entity_id}, session=session
        )
        if entity and event.endswith("requested"):
            recipients = [
                (str(row["_id"]), {"admin": True}, "/recruitment?view=admin")
                for row in db.users.find(
                    {"recruitment_admin": True}, {"_id": 1}, session=session
                )
            ]
        elif entity:
            recipients = [
                (
                    member["user_id"],
                    {"org_id": entity_id},
                    org_path(entity_id, "settings"),
                )
                for member in _members(db, [entity_id], session)
            ]
        title = "Organization approval updated"
    elif event in {"invitation_accepted", "invitation_declined"}:
        entity_type = "invitation"
        entity = db.recruitment_invitations.find_one(
            {"_id": entity_id}, session=session
        )
        if entity:
            recipients = [
                (
                    member["user_id"],
                    {"org_id": entity["org_id"]},
                    org_path(entity["org_id"], "work"),
                )
                for member in _members(db, [entity["org_id"]], session)
            ]
        title = "Invitation response received"
    else:
        return
    if not entity:
        return
    message = "There is a new response or request to review. Open the relevant workspace for its current status and next step."
    for recipient, scope, path in recipients:
        write_notice(
            db,
            recipient,
            user_id(actor),
            event,
            entity_type,
            entity,
            title,
            message,
            scope,
            path,
            session,
        )


COLLECTIONS = {
    "partnership": "recruitment_partnerships",
    "collaboration": "recruitment_collaborations",
    "application": "recruitment_interviewer_applications",
    "organization": "recruitment_organizations",
    "ownership_transfer": "recruitment_ownership_transfers",
    "invitation": "recruitment_invitations",
}


def workflow_accessible(db, row, user):
    scope = row.get("scope", {})
    entity_type = row.get("entity_type")
    if (
        entity_type not in COLLECTIONS
        or not user.get("email_verified")
        or row.get("user_id") != user_id(user)
    ):
        return False
    entity = db[COLLECTIONS[entity_type]].find_one({"_id": row.get("entity_id")})
    if not entity or (
        row.get("event") == "request_reminder" and entity.get("status") != "pending"
    ):
        return False
    if scope.get("admin"):
        return admin(user)
    if scope.get("self"):
        return scope["self"] == user_id(user) == entity.get("interviewer_id")
    if scope.get("participant") and user_id(user) not in {
        entity.get("from_user_id"),
        entity.get("to_user_id"),
    }:
        return False
    return (
        db.recruitment_memberships.find_one(
            {
                "_id": key(scope.get("org_id", ""), user_id(user)),
                "active": True,
                "role": {
                    "$in": ["owner", "recruiter", "viewer"]
                    if scope.get("participant")
                    else ["owner", "recruiter"]
                },
            }
        )
        is not None
    )


@router.get("/action-summary")
def action_summary(db=Depends(recruitment_db), user=Depends(require_user)):
    uid, actions = user_id(user), []
    if not user.get("email_verified"):
        return {"total": 0, "actions": [], "unread": 0}
    memberships = list(
        db.recruitment_memberships.find(
            {"user_id": uid, "active": True, "role": {"$in": ["owner", "recruiter"]}}
        )
    )
    policy = workflow_policy(db)

    def add(label, collection, query, path, overdue=False):
        count = db[collection].count_documents(query)
        if count:
            actions.append(
                {"label": label, "count": count, "path": path, "overdue": overdue}
            )

    for member in memberships:
        org_id = member["org_id"]
        for kind, collection in (
            ("Partner replies", "recruitment_partnerships"),
            ("Interview request replies", "recruitment_collaborations"),
        ):
            query = {
                "organization_ids": org_id,
                "requested_by_org_id": {"$ne": org_id},
                "requested_by": {"$ne": uid},
                "status": "pending",
            }
            add(kind, collection, query, org_path(org_id))
        add(
            "Interviewer applications",
            "recruitment_interviewer_applications",
            {"org_id": org_id, "status": "applied"},
            org_path(org_id, "interviewers"),
        )
        add(
            "Candidates to book",
            "recruitment_bookings",
            {
                "org_id": org_id,
                "status": "awaiting_assignment",
                "candidate_user_id": {"$ne": uid},
                "interviewer_id": {"$ne": uid},
            },
            org_path(org_id, "work", stage="interviews", status="awaiting_assignment"),
        )
        add(
            "Declined offers to reassign",
            "recruitment_bookings",
            {"org_id": org_id, "status": "declined", "candidate_user_id": {"$ne": uid}, "interviewer_id": {"$ne": uid}},
            org_path(org_id, "work", stage="interviews", status="declined"),
        )
        add(
            "Evaluations to review",
            "recruitment_bookings",
            {
                "org_id": org_id,
                "status": "evaluated",
                "candidate_user_id": {"$ne": uid},
                "interviewer_id": {"$ne": uid},
            },
            org_path(org_id, "work", stage="interviews", status="evaluated"),
        )
        add(
            "Offers and quotation approvals",
            "recruitment_bookings",
            {"org_id": org_id, "status": "offered", "candidate_user_id": {"$ne": uid}, "interviewer_id": {"$ne": uid}},
            org_path(org_id, "work", stage="interviews", status="offered"),
        )
        add(
            "Reviewed feedback to release",
            "recruitment_bookings",
            {"org_id": org_id, "status": "reviewed", "released_evaluation": None, "candidate_user_id": {"$ne": uid}, "interviewer_id": {"$ne": uid}},
            org_path(org_id, "work", stage="interviews", status="reviewed"),
        )
        add(
            "Ownership handover",
            "recruitment_ownership_transfers",
            {
                "_id": org_id,
                "to_user_id": uid,
                "status": "pending",
                "expires_at": {"$gt": now()},
            },
            org_path(org_id, "settings"),
        )
    add(
        "Invitations to accept",
        "recruitment_invitations",
        {"email": user["email"], "status": "pending", "expires_at": {"$gt": now()}},
        "/recruitment?view=inbox",
    )
    add(
        "Interview offers",
        "recruitment_bookings",
        {"interviewer_id": uid, "status": "offered"},
        "/recruitment?view=professional&section=assignments&status=offered",
    )
    add(
        "Evaluations to submit or correct",
        "recruitment_bookings",
        {
            "interviewer_id": uid,
            "status": {"$in": ["in_progress", "correction_requested"]},
        },
        "/recruitment?view=professional&section=assignments",
    )
    if admin(user):
        actual_orgs = [
            member["org_id"]
            for member in db.recruitment_memberships.find(
                {"user_id": uid, "active": True}
            )
        ]
        add(
            "Organization approval",
            "recruitment_organizations",
            {"verification": "pending", "_id": {"$nin": actual_orgs}},
            "/recruitment?view=admin&section=organizations",
        )
        add(
            "Professional verification",
            "recruitment_professionals",
            {"status": "pending", "_id": {"$ne": uid}},
            "/recruitment?view=admin&section=interviewers",
        )
        add(
            "Quotations to prepare",
            "recruitment_bookings",
            {"status": "offered", "quote_id": None},
            "/recruitment?view=admin&section=interviews",
        )
        add(
            "Privacy requests",
            "privacy_requests",
            {"status": {"$in": ["pending", "in_review"]}},
            "/privacy/requests",
        )
    # Count unread after the same current-access checks used by the inbox.
    from app.recruitment.notifications import accessible

    unread = sum(
        accessible(db, row, user)
        for row in db.recruitment_notifications.find(
            {"user_id": uid, "read_at": None}
        ).limit(500)
    )
    return {
        "total": sum(item["count"] for item in actions),
        "actions": actions,
        "unread": unread,
        "unread_capped": unread == 500,
        "response_days": policy["response_days"],
    }


def generate_reminders(db, stamp=None):
    stamp = stamp or now()
    policy = workflow_policy(db)
    if not policy["reminders_enabled"]:
        return
    for kind, collection in (
        ("partnership", "recruitment_partnerships"),
        ("collaboration", "recruitment_collaborations"),
    ):
        for entity in (
            db[collection]
            .find(
                {
                    "status": "pending",
                    "created_at": {
                        "$lte": stamp - timedelta(hours=policy["reminder_after_hours"])
                    },
                }
            )
            .sort("created_at", 1)
            .limit(200)
        ):
            age = int((stamp - entity["created_at"]).total_seconds() // 3600)
            slot = str(
                (age - policy["reminder_after_hours"])
                // policy["reminder_repeat_hours"]
            )
            overdue = timing(entity, policy, stamp)["overdue"]
            for member in _members(db, entity["organization_ids"]):
                if member["org_id"] == entity["requested_by_org_id"]:
                    continue
                write_notice(
                    db,
                    member["user_id"],
                    None,
                    "request_reminder",
                    kind,
                    entity,
                    "Request waiting for your reply",
                    "This request has passed its response target. Review it or contact the other team."
                    if overdue
                    else "A request is waiting. Review it when ready; no decision will be made automatically.",
                    {"org_id": member["org_id"]},
                    org_path(member["org_id"]),
                    suffix=slot,
                )
