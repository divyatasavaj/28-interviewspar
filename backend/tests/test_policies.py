"""Policy acceptance and private data-request permissions; synthetic memory only."""
import copy
import os
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/policy_test")
os.environ.setdefault("JWT_SECRET", "synthetic-policy-test-secret-at-least-32-bytes")

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.database import get_db
from app.policies import PRIVACY_VERSION, TERMS_VERSION
from app.routes import auth, policies

ACCEPTANCE = {"accepted_terms": True, "terms_version": TERMS_VERSION, "privacy_version": PRIVACY_VERSION}


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def sort(self, fields):
        for field, direction in reversed(fields):
            self.rows.sort(key=lambda row: row[field], reverse=direction < 0)
        return self

    def skip(self, offset):
        self.rows = self.rows[offset:]
        return self

    def limit(self, count):
        self.rows = self.rows[:count]
        return self

    def __iter__(self):
        return iter(copy.deepcopy(self.rows))


class Collection:
    def __init__(self):
        self.rows = []

    def find(self, query):
        return Cursor([copy.deepcopy(row) for row in self.rows if all(row.get(k) == v for k, v in query.items())])

    def find_one(self, query):
        return next(iter(self.find(query)), None)

    def insert_one(self, row):
        value = copy.deepcopy(row)
        value.setdefault("_id", ObjectId())
        self.rows.append(value)
        return SimpleNamespace(inserted_id=value["_id"])

    def update_one(self, query, update):
        for row in self.rows:
            if all(row.get(k) == v for k, v in query.items()):
                row.update(copy.deepcopy(update.get("$set", {})))
                for field, value in update.get("$inc", {}).items():
                    row[field] = row.get(field, 0) + value
                for field, value in update.get("$push", {}).items():
                    row.setdefault(field, []).append(copy.deepcopy(value))
                return SimpleNamespace(modified_count=1)
        return SimpleNamespace(modified_count=0)


class Database(SimpleNamespace):
    def with_options(self, **_options):
        return self


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(users=Collection(), privacy_requests=Collection())
        app = FastAPI()
        app.include_router(auth.router, prefix="/api")
        app.include_router(policies.router, prefix="/api")
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)

    def account(self, name="candidate", administrator=False):
        response = self.client.post("/api/auth/signup", json={
            "name": name, "email": name + "@example.com", "password": "Synthetic-test-password-832", **ACCEPTANCE,
        })
        self.assertEqual(response.status_code, 201, response.text)
        row = next(row for row in self.db.users.rows if row["email"] == name + "@example.com")
        if administrator:
            row["recruitment_admin"] = True
        return {"Authorization": "Bearer " + response.json()["access_token"]}, row

    def test_signup_requires_explicit_current_acceptance_before_creating_user(self):
        payload = {"name": "Candidate", "email": "candidate@example.com", "password": "Synthetic-test-password-832"}
        for change, expected in [({}, 422), ({**ACCEPTANCE, "accepted_terms": False}, 422),
                                 ({**ACCEPTANCE, "accepted_terms": "true"}, 422),
                                 ({**ACCEPTANCE, "terms_version": "old"}, 409),
                                 ({**ACCEPTANCE, "privacy_version": "old"}, 409)]:
            response = self.client.post("/api/auth/signup", json={**payload, **change})
            self.assertEqual(response.status_code, expected, response.text)
            self.assertEqual(self.db.users.rows, [])

    def test_server_records_versions_and_acceptance_time_without_device_consent(self):
        before = datetime.now(timezone.utc)
        _, user = self.account()
        accepted = user["policy_acceptance"]
        self.assertEqual(accepted["terms_version"], TERMS_VERSION)
        self.assertEqual(accepted["privacy_version"], PRIVACY_VERSION)
        self.assertGreaterEqual(accepted["accepted_at"], before)
        self.assertLessEqual(accepted["accepted_at"], datetime.now(timezone.utc))
        self.assertEqual(accepted["source"], "signup")
        self.assertNotIn("camera_consent", user)
        self.assertNotIn("allow_ai", user)

    def test_existing_login_does_not_invent_acceptance(self):
        _, user = self.account()
        user.pop("policy_acceptance")
        response = self.client.post("/api/auth/login", json={"email": user["email"], "password": "Synthetic-test-password-832"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("policy_acceptance", user)

    def test_public_details_are_explicit_and_do_not_expose_unrelated_settings(self):
        with patch.dict(os.environ, {"POLICY_OPERATOR_NAME": "Synthetic Operator", "POLICY_SUPPORT_EMAIL": "support@example.com", "SMTP_PASSWORD": "never-publish"}):
            response = self.client.get("/api/policies")
        self.assertEqual(response.status_code, 200)
        value = response.json()
        self.assertEqual(value["operator_name"], "Synthetic Operator")
        self.assertEqual(value["terms_version"], TERMS_VERSION)
        self.assertEqual(value["finance_mode"], "test")
        self.assertFalse(value["live_payments_enabled"])
        self.assertNotIn("never-publish", response.text)

    def test_private_requests_require_login_and_remain_scoped_to_owner(self):
        self.assertEqual(self.client.get("/api/policies/requests").status_code, 401)
        owner, _ = self.account()
        other, _ = self.account("other")
        response = self.client.post("/api/policies/requests", headers=owner, json={"kind": "deletion", "message": "Please review removal of my recruitment records."})
        self.assertEqual(response.status_code, 201)
        self.assertIn("No account data has been deleted", response.json()["notice"])
        self.assertEqual(len(self.client.get("/api/policies/requests", headers=owner).json()["items"]), 1)
        self.assertEqual(self.client.get("/api/policies/requests", headers=other).json()["items"], [])
        self.assertEqual(self.client.get("/api/policies/requests?scope=all", headers=other).status_code, 403)
        denied = self.client.patch("/api/policies/requests/" + response.json()["_id"], headers=other, json={"status": "resolved", "version": 0, "response": "I am not the operator."})
        self.assertEqual(denied.status_code, 403)

    def test_admin_review_is_versioned_and_requester_can_see_response(self):
        owner, _ = self.account()
        operator, _ = self.account("operator", True)
        created = self.client.post("/api/policies/requests", headers=owner, json={"kind": "access", "message": "Please explain the data stored for my account."}).json()
        self.assertEqual(len(self.client.get("/api/policies/requests?scope=all", headers=operator).json()["items"]), 1)
        endpoint = "/api/policies/requests/" + created["_id"]
        body = {"version": 0, "status": "in_review", "response": "We are reviewing the requested account information."}
        self.assertEqual(self.client.patch(endpoint, headers=operator, json=body).status_code, 200)
        self.assertEqual(self.client.patch(endpoint, headers=operator, json=body).status_code, 409)
        row = self.client.get("/api/policies/requests", headers=owner).json()["items"][0]
        self.assertEqual(row["status"], "in_review")
        self.assertEqual(row["version"], 1)
        self.assertEqual(row["history"][0]["response"], body["response"])
        self.assertTrue(row["history"][0]["at"].endswith(('Z', '+00:00')))
        self.assertEqual(self.client.patch(endpoint, headers=operator, json={**body, "version": 1, "status": "resolved"}).status_code, 200)
        self.assertEqual(self.client.patch(endpoint, headers=operator, json={**body, "version": 2}).status_code, 409)

    def test_request_history_can_reach_more_than_twenty_records(self):
        owner, user = self.account()
        for index in range(21):
            self.db.privacy_requests.insert_one({"_id": str(index).zfill(3), "user_id": str(user["_id"]), "created_at": datetime.now(timezone.utc)})
        first = self.client.get("/api/policies/requests", headers=owner).json()
        second = self.client.get("/api/policies/requests?offset=20", headers=owner).json()
        self.assertEqual(len(first["items"]), 20)
        self.assertTrue(first["has_more"])
        self.assertEqual(len(second["items"]), 1)
        self.assertFalse(second["has_more"])


if __name__ == "__main__":
    unittest.main()
