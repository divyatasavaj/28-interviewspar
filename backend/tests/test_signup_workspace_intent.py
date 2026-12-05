"""Signup preferences survive sign-in without becoming recruitment permissions."""

from copy import deepcopy
import os
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017")
os.environ.setdefault("JWT_SECRET", "test-workspace-intent-secret-with-enough-entropy")

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_db
from app.policies import PRIVACY_VERSION, TERMS_VERSION
from app.routes import auth
from app.workspace import saved_workspace_intent


class SignupWorkspaceIntentTests(unittest.TestCase):
    def setUp(self):
        self.users = []
        self.db = SimpleNamespace(users=MagicMock())
        self.collections = []
        for name in ("memberships", "organizations", "professionals", "invitations", "bookings", "students"):
            collection = MagicMock()
            collection.find.return_value = []
            collection.find_one.return_value = None
            setattr(self.db, "recruitment_" + name, collection)
            self.collections.append(collection)
        self.db.users.find_one.side_effect = lambda query: next((deepcopy(user) for user in self.users
            if all(user.get(key) == value for key, value in query.items())), None)
        self.db.users.insert_one.side_effect = self.insert_user
        application = FastAPI()
        application.include_router(auth.router, prefix="/api")
        application.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(application)

    def insert_user(self, user):
        row = {**deepcopy(user), "_id": ObjectId()}
        self.users.append(row)
        return SimpleNamespace(inserted_id=row["_id"])

    def signup(self, **changes):
        return self.client.post("/api/auth/signup", json={
            "name": "Test person", "email": "person@example.com", "password": "Practice-pass-823",
            "accepted_terms": True, "terms_version": TERMS_VERSION, "privacy_version": PRIVACY_VERSION,
            **changes,
        })

    def assert_no_permissions(self, response):
        self.assertEqual(response["workspace"], {
            "admin": False, "organizations": [], "professional_status": None,
            "has_candidate_interviews": False, "has_interviewer_assignments": False,
            "has_invitations": False, "is_college_student": False,
        })
        for collection in self.collections:
            collection.insert_one.assert_not_called()
            collection.update_one.assert_not_called()

    def test_each_intent_is_saved_and_restored_after_a_later_sign_in_without_privileges(self):
        for intent in ("learner", "company", "college", "interviewer"):
            with self.subTest(intent=intent):
                email = intent + "@example.com"
                created = self.signup(email=email, workspace_intent=intent, recruitment_admin=True,
                    workspace={"admin": True}, professional_status="approved", role="owner", admin_password_only_login=True)
                self.assertEqual(created.status_code, 201, created.text)
                stored = self.users[-1]
                self.assertEqual(stored["workspace_intent"], intent)
                self.assertNotIn("recruitment_admin", stored)
                self.assertNotIn("admin_password_only_login", stored)
                self.assertNotIn("role", stored)
                self.assertNotIn("workspace", stored)
                signed_in = self.client.post("/api/auth/login", json={"email": email, "password": "Practice-pass-823"})
                self.assertEqual(signed_in.status_code, 200, signed_in.text)
                current = self.client.get("/api/auth/me", headers={"Authorization": "Bearer " + signed_in.json()["access_token"]})
                self.assertEqual(current.status_code, 200, current.text)
                self.assertEqual(current.json()["workspace_intent"], intent)
                self.assert_no_permissions(current.json())

    def test_omitted_intent_and_preexisting_accounts_default_to_learner(self):
        created = self.signup()
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(self.users[0]["workspace_intent"], "learner")
        self.users[0].pop("workspace_intent")
        current = self.client.get("/api/auth/me", headers={"Authorization": "Bearer " + created.json()["access_token"]})
        self.assertEqual(current.status_code, 200, current.text)
        self.assertEqual(current.json()["workspace_intent"], "learner")
        self.assert_no_permissions(current.json())

    def test_invalid_or_privileged_intents_are_rejected_before_user_creation(self):
        for value in ("admin", "owner", "recruiter", "approved", "Company", None, True, {"admin": True}):
            with self.subTest(value=value):
                response = self.signup(workspace_intent=value)
                self.assertEqual(response.status_code, 422, response.text)
        self.db.users.insert_one.assert_not_called()
        self.assertEqual(self.users, [])

    def test_posted_profile_preferences_cannot_replace_signup_intent_or_permissions(self):
        created = self.signup(workspace_intent="college")
        response = self.client.put("/api/auth/profile", headers={"Authorization": "Bearer " + created.json()["access_token"]},
            json={"workspace_intent": "admin", "recruitment_admin": True, "workspace": {"admin": True}})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["workspace_intent"], "college")
        self.db.users.update_one.assert_not_called()
        self.assert_no_permissions(response.json())

    def test_legacy_invalid_preferences_fall_back_without_becoming_capabilities(self):
        for value in (None, "admin", {"admin": True}):
            with self.subTest(value=value):
                self.assertEqual(saved_workspace_intent({"workspace_intent": value}), "learner")

    def test_only_trusted_explicit_admin_exception_allows_direct_password_login(self):
        self.signup()
        user = self.users[0]
        user['recruitment_admin'] = True
        credentials = {'email': 'person@example.com', 'password': 'Practice-pass-823'}
        challenge = {'mfa_required': True, 'enrollment_required': True, 'challenge_token': 'restricted-setup'}
        with patch.dict(os.environ, {'ADMIN_MFA_REQUIRED': 'true'}), patch(
            'app.routes.account_security.issue_challenge', return_value=challenge
        ) as issue:
            for invalid in (None, False, 'true', 1):
                user['admin_password_only_login'] = invalid
                result = self.client.post('/api/auth/login', json=credentials)
                self.assertTrue(result.json()['mfa_required'])
                self.assertIsNone(result.json()['access_token'])
            issue.reset_mock()
            user['admin_password_only_login'] = True
            result = self.client.post('/api/auth/login', json=credentials)
            self.assertEqual(result.status_code, 200)
            self.assertFalse(result.json()['mfa_required'])
            issue.assert_not_called()
            token = result.json()['access_token']
            current = self.client.get('/api/auth/me', headers={'Authorization': 'Bearer ' + token})
            self.assertEqual(current.status_code, 200)
            self.assertTrue(current.json()['workspace']['admin'])
            user['mfa'] = {'enabled': True}
            self.assertTrue(self.client.post('/api/auth/login', json=credentials).json()['mfa_required'])


if __name__ == "__main__":
    unittest.main()
