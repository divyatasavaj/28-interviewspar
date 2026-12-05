"""Registration saves pending applications without enabling recruitment actions."""

from copy import deepcopy
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017")
os.environ.setdefault("JWT_SECRET", "test-organization-registration-secret")

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_db
from app.recruitment import organization_flows
from app.routes import recruitment
from app.routes.auth import require_user


class OrganizationRegistrationTests(unittest.TestCase):
    def setUp(self):
        self.user = {"_id": ObjectId(), "name": "Test applicant", "email": "applicant@example.com", "email_verified": False}
        self.organizations, self.memberships, self.events = [], [], []
        self.db = MagicMock()
        self.db.__getitem__.side_effect = lambda name: getattr(self.db, name)
        self.db.recruitment_organizations.find_one.side_effect = self.find_organization
        self.db.recruitment_organizations.insert_one.side_effect = lambda row, **kwargs: self.organizations.append(deepcopy(row))
        self.db.recruitment_memberships.find_one.side_effect = lambda query, **kwargs: next((deepcopy(row) for row in self.memberships
            if all(row.get(key) == value for key, value in query.items())), None)
        self.db.recruitment_memberships.insert_one.side_effect = lambda row, **kwargs: self.memberships.append(deepcopy(row))
        self.db.recruitment_resources.update_one.side_effect = lambda *args, **kwargs: self.events.append("resource_gate")
        transaction = lambda database, action: action("test-transaction")
        for target in ("app.routes.recruitment.transact", "app.recruitment.organization_flows.transact"):
            guard = patch(target, side_effect=transaction)
            guard.start()
            self.addCleanup(guard.stop)
        audit = patch("app.routes.recruitment.audit")
        self.audit = audit.start()
        self.addCleanup(audit.stop)
        self.application = FastAPI()
        self.application.include_router(recruitment.router, prefix="/api")
        self.application.include_router(organization_flows.router, prefix="/api")
        self.application.dependency_overrides[get_db] = lambda: self.db
        self.application.dependency_overrides[recruitment.recruitment_db] = lambda: self.db
        self.application.dependency_overrides[organization_flows.flow_db] = lambda: self.db
        self.application.dependency_overrides[require_user] = lambda: self.user
        self.client = TestClient(self.application)

    def find_organization(self, query, **kwargs):
        self.events.append("organization_lookup")
        for row in self.organizations:
            def value(path):
                result = row
                for key in path.split("."):
                    result = result.get(key) if isinstance(result, dict) else None
                return result
            if all(value(key) == expected for key, expected in query.items()):
                return deepcopy(row)
        return None

    def apply(self, kind="company", **changes):
        return self.client.post("/api/recruitment/organizations", json={
            "name": "Test " + kind, "kind": kind, "website": "https://example.com",
            "registration_application": True,
            "review_message": "I represent this organization and can provide identity evidence for platform review.",
            **changes,
        })

    def test_unverified_company_and_college_applicants_receive_pending_owned_receipts(self):
        for kind in ("company", "college"):
            with self.subTest(kind=kind):
                response = self.apply(kind)
                self.assertEqual(response.status_code, 201, response.text)
                receipt = response.json()
                self.assertEqual(receipt["verification"], "pending")
                self.assertTrue(receipt["registration_application"])
                self.assertEqual(receipt["access"], "owner")
                self.assertNotIn("review_message", receipt)
                stored, membership = self.organizations[-1], self.memberships[-1]
                self.assertEqual(stored["approval_request"]["requested_by"], str(self.user["_id"]))
                self.assertEqual(stored["approval_request"]["message"], receipt["approval_request"]["message"])
                self.assertEqual(membership["org_id"], stored["_id"])
                self.assertEqual(membership["user_id"], str(self.user["_id"]))
                self.assertEqual(membership["role"], "owner")
                self.assertNotIn("review_message", stored)
                self.assertNotIn("recruitment_admin", self.user)
                self.assertFalse(self.user["email_verified"])
        self.assertEqual([call.args[2] for call in self.audit.call_args_list],
                         ["organization_created", "organization_approval_requested"] * 2)
        for collection in (self.db.recruitment_organizations, self.db.recruitment_memberships):
            self.assertTrue(all(call.kwargs["session"] == "test-transaction" for call in collection.insert_one.call_args_list))

    def test_default_creation_still_requires_existing_verified_identity(self):
        for extra in ({}, {"registration_application": False}):
            response = self.client.post("/api/recruitment/organizations", json={"name": "Test company", "kind": "company", **extra})
            self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(self.organizations, [])
        self.assertEqual(self.memberships, [])

    def test_verified_default_creation_keeps_original_unverified_profile_behavior(self):
        self.user["email_verified"] = True
        response = self.client.post("/api/recruitment/organizations", json={"name": "Test company", "kind": "company"})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["verification"], "unverified")
        self.assertNotIn("registration_application", response.json())
        self.assertNotIn("approval_request", response.json())

    def test_application_requires_authentication_and_valid_explicit_evidence(self):
        for changes in ({"review_message": "Too short"}, {"review_message": " " * 30},
                        {"review_message": "x" * 2001}, {"registration_application": "true"}):
            response = self.apply(**changes)
            self.assertEqual(response.status_code, 422, response.text)
        self.application.dependency_overrides.pop(require_user)
        response = self.apply()
        self.assertEqual(response.status_code, 401, response.text)
        self.assertEqual(self.organizations, [])

    def test_client_cannot_supply_approval_admin_or_another_owner(self):
        for changes in ({"verification": "approved"}, {"recruitment_admin": True},
                        {"owner_id": "someone-else"}, {"approval_request": {"requested_by": "someone-else"}}):
            response = self.apply(**changes)
            self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.organizations, [])

    def test_pending_application_duplicate_is_guarded_before_insertion_per_user_and_kind(self):
        first = self.apply()
        self.assertEqual(first.status_code, 201, first.text)
        self.events.clear()
        duplicate = self.apply()
        self.assertEqual(duplicate.status_code, 409, duplicate.text)
        self.assertEqual(self.events[:2], ["resource_gate", "organization_lookup"])
        self.assertEqual(len(self.organizations), 1)
        self.assertEqual(len(self.memberships), 1)
        self.assertEqual(self.db.recruitment_resources.update_one.call_args.args[0],
            {"_id": "organization-registration:" + str(self.user["_id"]) + ":company"})
        self.assertEqual(self.db.recruitment_resources.update_one.call_args.kwargs["session"], "test-transaction")
        self.assertEqual(self.apply("college").status_code, 201)
        self.user = {**self.user, "_id": ObjectId(), "email": "other@example.com"}
        self.assertEqual(self.apply().status_code, 201)
        self.assertEqual(len(self.organizations), 3)

    def test_pending_registration_cannot_create_business_work_or_send_team_invites(self):
        receipt = self.apply().json()
        prefix = "/api/recruitment/organizations/" + receipt["_id"]
        opening = {"title": "Engineer", "domain": "Backend", "experience": "Junior", "skills": ["Python"],
            "description": "A valid test role description for checking authorization.", "criteria": [
                {"id": "technical", "label": "Technical", "guidance": "Evaluate the candidate's technical reasoning.", "max_score": 100}]}
        for path, payload in (("/openings", opening), ("/team-invitations", {"email": "invitee@example.com", "role": "viewer"}),
                              ("/approval-request", {"version": 0, "message": "A separate request cannot bypass identity checks."})):
            response = self.client.post(prefix + path, json=payload)
            self.assertEqual(response.status_code, 403, response.text)
        self.db.recruitment_openings.insert_one.assert_not_called()
        self.db.recruitment_invitations.insert_one.assert_not_called()
        # Completing identity later still does not make the pending organization approved.
        self.user["email_verified"] = True
        response = self.client.post(prefix + "/openings", json=opening)
        self.assertEqual(response.status_code, 409, response.text)
        self.db.recruitment_openings.insert_one.assert_not_called()

    def test_update_endpoint_cannot_reuse_registration_flag_to_change_approval_state(self):
        receipt = self.apply().json()
        response = self.client.put("/api/recruitment/organizations/" + receipt["_id"], json={
            "name": "Changed company", "kind": "company", "version": 0, "registration_application": True,
            "review_message": "An existing organization cannot use this shortcut."})
        self.assertEqual(response.status_code, 422, response.text)
        self.db.recruitment_organizations.update_one.assert_not_called()


if __name__ == "__main__":
    unittest.main()
