"""Navigation uses current resource evidence rather than a client-selected role."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/workspace_navigation_test")
os.environ.setdefault("JWT_SECRET", "workspace-navigation-test-secret-with-enough-entropy")

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_db
from app.routes import auth
from app.workspace import workspace_facts


class Collection:
    def __init__(self, rows=()):
        self.rows = list(rows)

    @staticmethod
    def matches(row, query):
        for field, expected in query.items():
            value = row.get(field)
            if isinstance(expected, dict):
                if "$in" in expected and value not in expected["$in"]:
                    return False
                if "$gt" in expected and (value is None or value <= expected["$gt"]):
                    return False
            elif value != expected:
                return False
        return True

    def find(self, query, projection=None):
        for row in self.rows:
            if self.matches(row, query):
                yield deepcopy({key: value for key, value in row.items()
                                if projection is None or key == "_id" or projection.get(key)})

    def find_one(self, query, projection=None):
        return next(self.find(query, projection), None)


class WorkspaceNavigationTests(unittest.TestCase):
    def setUp(self):
        self.user = {"_id": ObjectId(), "name": "Synthetic person", "email": "person@example.com",
                     "email_verified": True}
        self.uid = str(self.user["_id"])
        self.db = SimpleNamespace(**{
            "recruitment_" + name: Collection()
            for name in ["memberships", "organizations", "professionals", "invitations", "bookings", "students"]
        }, users=MagicMock())

    def test_no_resource_evidence_stays_personal_even_with_client_or_demo_role_fields(self):
        facts = workspace_facts(self.db, {**self.user, "demo_role": "company", "role": "admin",
                                         "recruitment_admin": "true", "workspace": {"admin": True}})
        self.assertEqual(facts, {
            "admin": False, "organizations": [], "professional_status": None,
            "has_candidate_interviews": False, "has_interviewer_assignments": False,
            "has_invitations": False, "is_college_student": False,
        })

    def test_only_current_owned_memberships_are_exposed_without_private_organization_fields(self):
        self.db.recruitment_memberships.rows = [
            {"user_id": self.uid, "active": True, "org_id": "company", "role": "viewer"},
            {"user_id": self.uid, "active": True, "org_id": "college", "role": "owner"},
            {"user_id": self.uid, "active": False, "org_id": "former", "role": "owner"},
            {"user_id": "other", "active": True, "org_id": "private", "role": "owner"},
            {"user_id": self.uid, "active": True, "org_id": "deleted", "role": "owner"},
        ]
        self.db.recruitment_organizations.rows = [
            {"_id": name, "name": "Synthetic " + name, "kind": "college" if name == "college" else "company",
             "verification": "pending" if name == "company" else "approved", "registration_application": name == "company",
             "gstin": "private", "billing_address": "private", "verification_note": "private"}
            for name in ["company", "college", "former", "private"]
        ]
        facts = workspace_facts(self.db, self.user)
        self.assertEqual(facts["organizations"], [
            {"id": "company", "name": "Synthetic company", "kind": "company", "access": "viewer",
             "verification": "pending", "registration_application": True},
            {"id": "college", "name": "Synthetic college", "kind": "college", "access": "owner",
             "verification": "approved", "registration_application": False},
        ])

    def test_capabilities_overlap_and_completed_history_is_not_lost_behind_recent_bookings(self):
        self.db.recruitment_bookings.rows = [
            {"_id": str(index), "candidate_user_id": "other", "interviewer_id": "other", "status": "scheduled"}
            for index in range(150)
        ] + [
            {"_id": "old-candidate", "candidate_user_id": self.uid, "status": "reviewed"},
            {"_id": "old-assignment", "interviewer_id": self.uid, "status": "cancelled"},
        ]
        self.db.recruitment_professionals.rows = [{"_id": self.uid, "status": "pending", "evidence": "private"}]
        self.db.recruitment_students.rows = [{"user_id": self.uid, "status": "accepted", "screening_note": "private"}]
        facts = workspace_facts(self.db, {**self.user, "recruitment_admin": True})
        self.assertTrue(facts["admin"])
        self.assertTrue(facts["has_candidate_interviews"])
        self.assertTrue(facts["has_interviewer_assignments"])
        self.assertTrue(facts["is_college_student"])
        self.assertEqual(facts["professional_status"], "pending")
        self.assertNotIn("private", str(facts))

    def test_invitations_require_verified_matching_recipient_pending_status_and_future_expiry(self):
        current = datetime.now(timezone.utc)
        row = {"_id": "invite", "email": self.user["email"], "status": "pending",
               "expires_at": current + timedelta(days=1), "token_hash": "private"}
        for overrides, verified, expected in [
            ({}, True, True), ({}, False, False),
            ({"email": "other@example.com"}, True, False),
            ({"status": "accepted"}, True, False),
            ({"expires_at": current - timedelta(seconds=1)}, True, False),
        ]:
            with self.subTest(overrides=overrides, verified=verified):
                self.db.recruitment_invitations.rows = [{**row, **overrides}]
                self.assertEqual(workspace_facts(self.db, {**self.user, "email_verified": verified})["has_invitations"], expected)
        self.db.recruitment_invitations.rows = [row]
        self.assertTrue(workspace_facts(self.db, {**self.user, "email": " PERSON@EXAMPLE.COM "})["has_invitations"])

    def test_declined_or_other_students_and_unlinked_candidate_email_do_not_create_membership(self):
        self.db.recruitment_students.rows = [
            {"user_id": self.uid, "status": "declined"},
            {"user_id": "other", "status": "accepted"},
        ]
        self.db.recruitment_bookings.rows = [{"candidate_email": self.user["email"], "candidate_user_id": None}]
        facts = workspace_facts(self.db, self.user)
        self.assertFalse(facts["is_college_student"])
        self.assertFalse(facts["has_candidate_interviews"])

    def test_me_and_profile_response_refresh_server_evidence_and_ignore_posted_privileges(self):
        application = FastAPI()
        application.include_router(auth.router, prefix="/api")
        application.dependency_overrides[get_db] = lambda: self.db
        application.dependency_overrides[auth.require_user] = lambda: self.user
        client = TestClient(application)
        first = client.get("/api/auth/me")
        self.assertEqual(first.status_code, 200, first.text)
        self.assertFalse(first.json()["workspace"]["admin"])
        self.db.recruitment_professionals.rows = [{"_id": self.uid, "status": "approved"}]
        changed = client.put("/api/auth/profile", json={"name": "Updated name", "workspace": {"admin": True},
                                                       "recruitment_admin": True})
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(changed.json()["name"], "Updated name")
        self.assertEqual(changed.json()["workspace"]["professional_status"], "approved")
        self.assertFalse(changed.json()["workspace"]["admin"])
        self.assertEqual(self.db.users.update_one.call_args.args[1], {"$set": {"name": "Updated name"}})
        self.user["recruitment_admin"] = True
        self.assertTrue(client.get("/api/auth/me").json()["workspace"]["admin"])
        self.user.pop("recruitment_admin")
        self.db.recruitment_professionals.rows.clear()
        refreshed = client.get("/api/auth/me").json()["workspace"]
        self.assertFalse(refreshed["admin"])
        self.assertIsNone(refreshed["professional_status"])


if __name__ == "__main__":
    unittest.main()
