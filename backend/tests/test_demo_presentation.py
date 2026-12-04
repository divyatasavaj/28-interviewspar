"""The client sample upgrade preserves edited and unmarked local work."""
from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
import unittest

from bson import ObjectId
from app.demo_data import ACCOUNTS, DEMO_SEED
from app.demo_data.presentation import LEGACY_NAMES, upgrade_demo_presentation


class Collection:
    def __init__(self, db):
        self.db, self.rows = db, []

    def find(self, query, **kwargs):
        return [deepcopy(row) for row in self.rows if all(row.get(key) == value for key, value in query.items())]

    def find_one(self, query, **kwargs):
        return next(iter(self.find(query)), None)

    def replace_one(self, query, value, **kwargs):
        self.db.writes += 1
        row = next(row for row in self.rows if all(row.get(key) == expected for key, expected in query.items()))
        row.clear()
        row.update(deepcopy(value))


class Session:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def start_transaction(self):
        return self


class Database:
    name = "interviewspar_demo_presentation_test"

    def __init__(self):
        self.collections, self.writes = {}, 0
        self.client = SimpleNamespace(start_session=lambda: Session())

    def __getitem__(self, name):
        return self.collections.setdefault(name, Collection(self))

    def __getattr__(self, name):
        return self[name]

    def list_collection_names(self):
        return list(self.collections)


class DemoPresentationTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.stamp = datetime(2026, 12, 4, 9, tzinfo=timezone.utc)
        accounts = {}
        for role in ACCOUNTS:
            user = {"_id": ObjectId(), "demo_seed": DEMO_SEED, "demo_role": role, "name": LEGACY_NAMES[role],
                    "email": ACCOUNTS[role]["email"], "hashed_password": "keep-this-hash", "token_version": 5}
            self.db.users.rows.append(user)
            accounts[role] = {"id": str(user["_id"]), "name": user["name"], "email": user["email"]}
        self.manifest = {"_id": DEMO_SEED, "demo_seed": DEMO_SEED, "status": "ready", "database": self.db.name,
                         "accounts": accounts, "recruitment": {"company_id": "company", "booking_ids": {"scheduled": "booking"}}}
        self.db.demo_seed_manifests.rows.append(deepcopy(self.manifest))
        self.db.recruitment_bookings.rows.extend([
            {"_id": "booking", "demo_seed": DEMO_SEED, "org_name": "DEMO Aster Hiring", "candidate_name": "Demo Student",
             "interviewer_name": "Demo Interviewer", "job_snapshot": {"title": "DEMO Backend Engineer"},
             "start": self.stamp, "status": "scheduled", "version": 4, "note": "Keep DEMO Aster Hiring in this edited explanation",
             "finance": {"collected_minor": 9000}},
            {"_id": "user-created-booking", "org_name": "DEMO Aster Hiring", "candidate_name": "Demo Student"},
        ])
        self.db.recruitment_quotes.rows.append({"_id": "quote", "demo_seed": DEMO_SEED, "company_total_minor": 110000,
                                               "customer_snapshot": {"name": "DEMO Aster Hiring"}, "approved_at": self.stamp})
        self.db.recruitment_memberships.rows.append({"_id": "member", "demo_seed": DEMO_SEED, "name": "Demo Company Owner"})

    def upgrade(self):
        return upgrade_demo_presentation(self.db, self.manifest, self.stamp)

    def test_untouched_labels_update_coherently_without_changing_work_or_identifiers(self):
        original = deepcopy(self.db.recruitment_bookings.rows)
        result = self.upgrade()
        row = self.db.recruitment_bookings.rows[0]
        self.assertEqual(row["org_name"], "Nexa Technologies")
        self.assertEqual(row["candidate_name"], "Arjun Mehta")
        self.assertEqual(row["interviewer_name"], "Rohan Desai")
        self.assertEqual(row["job_snapshot"]["title"], "Junior Backend Developer")
        for key in ("_id", "start", "status", "version", "note", "finance"):
            self.assertEqual(row[key], original[0][key])
        self.assertEqual(self.db.recruitment_bookings.rows[1], original[1])
        self.assertEqual(self.db.recruitment_quotes.rows[0]["customer_snapshot"]["name"], "Nexa Technologies")
        self.assertEqual(self.db.recruitment_quotes.rows[0]["company_total_minor"], 110000)
        self.assertEqual(self.db.recruitment_memberships.rows[0]["name"], "Priya Kapoor")
        self.assertEqual(result["recruitment"], self.manifest["recruitment"])
        for user in self.db.users.rows:
            self.assertEqual(user["name"], ACCOUNTS[user["demo_role"]]["name"])
            self.assertEqual(user["hashed_password"], "keep-this-hash")
            self.assertEqual(user["token_version"], 5)

    def test_edited_names_survive_and_repeated_upgrade_does_not_write(self):
        self.db.users.rows[0]["name"] = "My own student name"
        self.db.recruitment_bookings.rows[0]["candidate_name"] = "My own student name"
        result = self.upgrade()
        self.assertEqual(self.db.users.rows[0]["name"], "My own student name")
        self.assertEqual(result["accounts"]["student"]["name"], "My own student name")
        self.assertEqual(self.db.recruitment_bookings.rows[0]["candidate_name"], "My own student name")
        self.db.writes = 0
        self.assertEqual(upgrade_demo_presentation(self.db, result, self.stamp), result)
        self.assertEqual(self.db.writes, 0)

    def test_bad_database_or_account_ownership_refuses_all_writes(self):
        self.db.name = "production"
        with self.assertRaisesRegex(ValueError, "dedicated"):
            self.upgrade()
        self.db.name = self.manifest["database"]
        self.db.users.rows[-1].pop("demo_seed")
        with self.assertRaisesRegex(ValueError, "ownership marker"):
            self.upgrade()
        self.assertEqual(self.db.writes, 0)


if __name__ == "__main__":
    unittest.main()
