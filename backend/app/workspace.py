"""Small, server-derived navigation facts; resource authorization stays in its routes."""

from datetime import datetime, timezone
from typing import get_args

from app.schemas import WorkspaceIntent


def saved_workspace_intent(user) -> WorkspaceIntent:
    """Return an onboarding preference, never an authorization capability."""
    value = user.get("workspace_intent")
    return value if value in get_args(WorkspaceIntent) else "learner"


def workspace_facts(db, user):
    uid = str(user["_id"])
    memberships = {
        row["org_id"]: row["role"]
        for row in db.recruitment_memberships.find(
            {"user_id": uid, "active": True}, {"org_id": 1, "role": 1}
        )
    }
    organizations = []
    if memberships:
        organizations = [
            {"id": row["_id"], "name": row["name"], "kind": row["kind"],
             "access": memberships[row["_id"]], "verification": row.get("verification"),
             "registration_application": row.get("registration_application") is True}
            for row in db.recruitment_organizations.find(
                {"_id": {"$in": list(memberships)}},
                {"name": 1, "kind": 1, "verification": 1, "registration_application": 1}
            )
        ]
    professional = db.recruitment_professionals.find_one({"_id": uid}, {"status": 1})
    has_invitations = False
    if user.get("email_verified"):
        has_invitations = db.recruitment_invitations.find_one({
            "email": str(user["email"]).strip().lower(), "status": "pending",
            "expires_at": {"$gt": datetime.now(timezone.utc)},
        }, {"_id": 1}) is not None
    return {
        "admin": user.get("recruitment_admin") is True,
        "organizations": organizations,
        "professional_status": professional.get("status") if professional else None,
        "has_candidate_interviews": db.recruitment_bookings.find_one(
            {"candidate_user_id": uid}, {"_id": 1}
        ) is not None,
        "has_interviewer_assignments": db.recruitment_bookings.find_one(
            {"interviewer_id": uid}, {"_id": 1}
        ) is not None,
        "has_invitations": has_invitations,
        "is_college_student": db.recruitment_students.find_one(
            {"user_id": uid, "status": "accepted"}, {"_id": 1}
        ) is not None,
    }
