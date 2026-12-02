"""Credential repair stays restricted to owned demo records and preserves history."""
import os
os.environ.setdefault("JWT_SECRET", "synthetic-demo-credential-test-secret")

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import re
from types import SimpleNamespace
import unittest

from bson import ObjectId
from app.auth import hash_password, verify_password
from app.demo_data import ACCOUNTS, DEMO_CREDENTIALS_VERSION, DEMO_PASSWORD, DEMO_SEED, seed_demo
from app.demo_data.credentials import refresh_demo_logins


class Collection:
    def __init__(self, db):
        self.db, self.rows = db, []

    def find(self, query, *args, **kwargs):
        return [deepcopy(row) for row in self.rows if all(row.get(key) == value for key, value in query.items())]

    def find_one(self, query, *args, **kwargs):
        return next(iter(self.find(query)), None)

    def replace_one(self, query, document, **kwargs):
        self.db.writes += 1
        row = next(row for row in self.rows if all(row.get(key) == value for key, value in query.items()))
        row.clear()
        row.update(deepcopy(document))

    def update_one(self, query, updates, **kwargs):
        self.db.writes += 1
        row = next(row for row in self.rows if all(row.get(key) == value for key, value in query.items()))
        for key, value in updates.get("$set", {}).items():
            current = row
            parts = key.split(".")
            for part in parts[:-1]:
                current = current.setdefault(part, {})
            current[parts[-1]] = deepcopy(value)
        for key, value in updates.get("$inc", {}).items():
            row[key] = row.get(key, 0) + value


class Session:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        return False

    def start_transaction(self):
        self.db.transactions += 1
        return self


class Database:
    name = "interviewspar_demo_credentials_test"

    def __init__(self):
        self.collections, self.writes, self.transactions = {}, 0, 0
        self.client = SimpleNamespace(start_session=lambda: Session(self))

    def __getitem__(self, name):
        return self.collections.setdefault(name, Collection(self))

    def __getattr__(self, name):
        return self[name]

    def list_collection_names(self):
        return list(self.collections)


class DemoCredentialTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.stamp = datetime(2026, 12, 2, 9, tzinfo=timezone.utc)
        self.users = {}
        for role in ACCOUNTS:
            user = {"_id": ObjectId(), "email": "demo." + role + "@example.com", "name": "Edited " + role,
                    "hashed_password": "old-hash", "email_verified": role != "unverified", "token_version": 4,
                    "demo_seed": DEMO_SEED, "demo_role": role,
                    "recruitment_admin": role == "admin", "preparation": {"completed": ["saved-task"]},
                    "email_links": {"reset": {"hash": "old-link"}}}
            self.users[role] = user
            self.db.users.rows.append(user)
        self.manifest = {"_id": DEMO_SEED, "demo_seed": DEMO_SEED, "status": "ready", "database": self.db.name,
                         "created_at": self.stamp, "password": "DemoPass@123",
                         "accounts": {role: {"id": str(user["_id"]), "email": user["email"]} for role, user in self.users.items()},
                         "practice": {"session_id": "saved-session"}, "recruitment": {"interview": "saved-booking"}}
        self.db.demo_seed_manifests.rows.append(deepcopy(self.manifest))
        email = self.users["candidate"]["email"]
        self.db.recruitment_bookings.rows.extend([
            {"_id": "saved-booking", "demo_seed": DEMO_SEED, "candidate_email": email,
             "nested": [{"email": email}], "note": "Keep " + email, "status": "reviewed", "evaluation": {"score": 4}},
            {"_id": "unmarked-booking", "candidate_email": email},
        ])

    def migrate(self, repair=False):
        return refresh_demo_logins(self.db, self.manifest, self.stamp, repair=repair)

    def test_upgrade_keeps_identity_permissions_and_test_results_with_simple_working_passwords(self):
        original_ids = {role: user["_id"] for role, user in self.users.items()}
        result = self.migrate()
        self.assertEqual(result["credentials_version"], DEMO_CREDENTIALS_VERSION)
        self.assertEqual(self.db.transactions, 1)
        for role, user in self.users.items():
            self.assertEqual(user["_id"], original_ids[role])
            self.assertEqual(user["email"], ACCOUNTS[role]["email"])
            self.assertTrue(verify_password(DEMO_PASSWORD, user["hashed_password"]))
            self.assertEqual(user["name"], "Edited " + role)
            self.assertEqual(user["preparation"]["completed"], ["saved-task"])
            self.assertEqual(user["token_version"], 5)
            self.assertEqual(user["recruitment_admin"], role == "admin")
        row, unmarked = self.db.recruitment_bookings.rows
        self.assertEqual(row["candidate_email"], "candidate@example.com")
        self.assertEqual(row["nested"], [{"email": "candidate@example.com"}])
        self.assertEqual(row["note"], "Keep demo.candidate@example.com")
        self.assertEqual(row["evaluation"], {"score": 4})
        self.assertEqual(unmarked["candidate_email"], "demo.candidate@example.com")
        self.assertEqual(result["practice"], self.manifest["practice"])
        self.assertEqual(result["recruitment"], self.manifest["recruitment"])

    def test_ordinary_rerun_preserves_changed_password_and_does_not_write(self):
        self.migrate()
        changed = hash_password("ChangedByTester123")
        self.users["student"]["hashed_password"] = changed
        self.users["student"]["email_verified"] = False
        self.db.writes = 0
        result = seed_demo(self.db, now=self.stamp)
        self.assertEqual(result["credentials_version"], DEMO_CREDENTIALS_VERSION)
        self.assertEqual(self.db.writes, 0)
        self.assertEqual(self.users["student"]["hashed_password"], changed)
        self.assertFalse(self.users["student"]["email_verified"])

    def test_explicit_repair_restores_primary_verification_and_revokes_sessions_and_reset_links(self):
        self.migrate()
        old_links = deepcopy(self.db.demo_seed_manifests.rows[0]["account_links"])
        self.users["student"]["email_verified"] = False
        result = seed_demo(self.db, now=self.stamp, refresh_logins=True)
        self.assertTrue(self.users["student"]["email_verified"])
        self.assertFalse(self.users["unverified"]["email_verified"])
        self.assertEqual(self.users["student"]["token_version"], 6)
        self.assertNotEqual(result["account_links"]["reset"]["path"], old_links["reset"]["path"])
        self.assertEqual(result["account_links"]["reset"]["email"], "unverified@example.com")
        self.assertEqual(self.users["unverified"]["email_links"]["reset"]["password_version"], self.users["unverified"]["hashed_password"])
        self.assertEqual(self.users["student"]["email_links"], {})

    def test_last_account_email_conflict_refuses_all_changes_before_any_writes(self):
        self.db.users.rows.append({"_id": ObjectId(), "email": "pending@example.com"})
        original = deepcopy(self.db.users.rows)
        with self.assertRaisesRegex(ValueError, "already belongs"):
            self.migrate()
        self.assertEqual(self.db.writes, 0)
        self.assertEqual(self.db.users.rows, original)

    def test_ordinary_database_and_unmarked_manifest_or_account_are_rejected(self):
        self.db.name = "production"
        with self.assertRaisesRegex(ValueError, "dedicated"):
            self.migrate()
        self.db.name = "interviewspar_demo_credentials_test"
        self.manifest.pop("demo_seed")
        with self.assertRaisesRegex(ValueError, "ownership marker"):
            self.migrate()
        self.manifest["demo_seed"] = DEMO_SEED
        self.users["admin"].pop("demo_seed")
        with self.assertRaisesRegex(ValueError, "missing its demo ownership"):
            self.migrate()
        self.assertEqual(self.db.writes, 0)


class AdvertisedDemoLoginTests(unittest.TestCase):
    def test_demo_switcher_advertises_exactly_the_seeded_accounts_and_password(self):
        helper = (Path(__file__).resolve().parents[2] / "frontend/src/components/DemoWorkspace.jsx").read_text()
        advertised = set(re.findall(r"\['[^']+','([^']+)','([^']+)'\]", helper))
        self.assertEqual(advertised, {(account["email"], account["path"]) for account in ACCOUNTS.values()})
        self.assertEqual(re.search(r"login\(email,'([^']+)'\)", helper).group(1), DEMO_PASSWORD)
        self.assertEqual(re.search(r"All passwords: <code>([^<]+)</code>", helper).group(1), DEMO_PASSWORD)


if __name__ == "__main__":
    unittest.main()
