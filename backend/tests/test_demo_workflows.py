"""Upgrade only the known synthetic pack, preserving tester edits and identities."""
import os
os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/demo_workflow_unit")
os.environ.setdefault("JWT_SECRET", "synthetic-demo-workflow-unit-secret")

from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
import unittest

from bson import ObjectId

from app.demo_data import ACCOUNTS, DEMO_SEED
from app.demo_data.workflows import upgrade_demo_workflows
from app.recruitment.partnerships import partnership_id, require_collaboration


class Collection:
    def __init__(self, db):
        self.db, self.rows = db, []

    def find_one(self, query, **kwargs):
        return next((deepcopy(row) for row in self.rows if all(row.get(name) == value for name, value in query.items())), None)

    def find(self, query, **kwargs):
        return [deepcopy(row) for row in self.rows if all(row.get(name) == value for name, value in query.items())]

    def insert_one(self, row, **kwargs):
        self.db.writes += 1
        self.rows.append(deepcopy(row))

    def replace_one(self, query, document, **kwargs):
        self.db.writes += 1
        found = next(row for row in self.rows if all(row.get(name) == value for name, value in query.items()))
        found.clear()
        found.update(deepcopy(document))


class Session:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def start_transaction(self):
        return self


class Database:
    name = "interviewspar_demo_workflows_unit"

    def __init__(self):
        self.collections, self.writes = {}, 0
        self.client = SimpleNamespace(start_session=Session)

    def __getitem__(self, name):
        return self.collections.setdefault(name, Collection(self))

    def __getattr__(self, name):
        return self[name]


class DemoWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.stamp = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
        self.users = {}
        for role, account in ACCOUNTS.items():
            row = {"_id": ObjectId(), "name": account["name"], "email": account["email"],
                   "demo_role": role, "demo_seed": DEMO_SEED}
            self.users[role] = row
            self.db.users.rows.append(row)
        self.company = {"_id": "company", "name": "DEMO Company", "kind": "company", "verification": "approved", "demo_seed": DEMO_SEED}
        self.college = {"_id": "college", "name": "DEMO College", "kind": "college", "verification": "approved", "demo_seed": DEMO_SEED}
        self.db.recruitment_organizations.rows = [self.company, self.college]
        self.job = {"_id": "job", "org_id": "company", "title": "DEMO Backend role", "domain": "Backend",
                    "status": "open", "partner_college_ids": ["college"], "demo_seed": DEMO_SEED,
                    "criteria": [{"id": "api", "label": "API reasoning", "max_score": 5, "guidance": "Explain API validation using concrete examples."}],
                    "instructions": "Discuss tradeoffs and show edge-case reasoning."}
        self.db.recruitment_openings.rows = [self.job]
        self.manifest = {"_id": DEMO_SEED, "demo_seed": DEMO_SEED, "status": "ready", "database": self.db.name,
                         "accounts": {role: {**account, "id": str(self.users[role]["_id"])} for role, account in ACCOUNTS.items()},
                         "recruitment": {"company_id": "company", "college_id": "college", "opening_ids": ["job"]},
                         "practice": {"saved": "original-session"}}
        self.db.demo_seed_manifests.rows = [deepcopy(self.manifest)]

    def upgrade(self):
        return upgrade_demo_workflows(self.db, self.db.demo_seed_manifests.rows[0], self.stamp)

    def test_upgrade_seeds_valid_owned_examples_and_keeps_original_ids_and_private_records(self):
        original_users, original_jobs = deepcopy(self.db.users.rows), deepcopy(self.db.recruitment_openings.rows)
        result = self.upgrade()
        self.assertEqual(result["workflows_version"], 1)
        self.assertEqual(result["accounts"]["candidate"]["path"], "/dashboard")
        self.assertEqual(result["practice"], {"saved": "original-session"})
        self.assertEqual(self.db.users.rows, original_users)
        self.assertEqual(self.db.recruitment_openings.rows, original_jobs)
        self.assertEqual(require_collaboration(self.db, self.job, "college")["status"], "active")
        from app.recruitment.opportunities import Opportunity
        opportunity = self.db.recruitment_interviewer_opportunities.rows[0]
        Opportunity.model_validate({name: opportunity[name] for name in Opportunity.model_fields})
        self.assertEqual(opportunity["status"], "open")
        for name in ("recruitment_partnerships", "recruitment_collaborations", "recruitment_interviewer_opportunities"):
            for row in self.db[name].rows:
                self.assertEqual(row["demo_seed"], DEMO_SEED)
        self.assertNotEqual(self.db.recruitment_partnerships.rows[0]["requested_by"], self.db.recruitment_partnerships.rows[0]["responded_by"])

    def test_rerun_preserves_ended_relationship_and_closed_opportunity_without_writes(self):
        self.upgrade()
        self.db.recruitment_partnerships.rows[0]["status"] = "ended"
        self.db.recruitment_interviewer_opportunities.rows[0]["status"] = "closed"
        self.db.writes = 0
        self.upgrade()
        self.assertEqual(self.db.writes, 0)
        self.assertEqual(self.db.recruitment_partnerships.rows[0]["status"], "ended")
        self.assertEqual(self.db.recruitment_interviewer_opportunities.rows[0]["status"], "closed")

    def test_existing_relationship_decisions_and_removed_colleges_are_not_restored(self):
        self.db.recruitment_partnerships.rows = [{"_id": partnership_id("company", "college"), "status": "ended", "demo_seed": DEMO_SEED}]
        self.job["partner_college_ids"] = []
        self.upgrade()
        self.assertEqual(self.db.recruitment_partnerships.rows[0]["status"], "ended")
        self.assertEqual(self.db.recruitment_collaborations.rows, [])
        self.assertEqual(self.job["partner_college_ids"], [])

    def test_suspended_organizations_stay_suspended_and_receive_no_active_connection(self):
        self.college["verification"] = "suspended"
        result = self.upgrade()
        self.assertEqual(self.college["verification"], "suspended")
        self.assertIsNone(result["workflow_examples"]["partnership_id"])
        self.assertEqual(self.db.recruitment_partnerships.rows, [])
        self.assertEqual(self.db.recruitment_collaborations.rows, [])

    def test_unmarked_collision_or_account_prevents_all_writes(self):
        self.db.recruitment_partnerships.rows = [{"_id": partnership_id("company", "college"), "status": "active"}]
        with self.assertRaisesRegex(ValueError, "unmarked"):
            self.upgrade()
        self.assertEqual(self.db.writes, 0)
        self.db.recruitment_partnerships.rows.clear()
        self.users["admin"].pop("demo_seed")
        with self.assertRaisesRegex(ValueError, "missing demo ownership"):
            self.upgrade()
        self.assertEqual(self.db.writes, 0)

    def test_ordinary_database_and_incomplete_or_foreign_manifest_are_not_adopted(self):
        self.db.name = "production"
        with self.assertRaisesRegex(ValueError, "dedicated"):
            self.upgrade()
        self.db.name = self.manifest["database"]
        self.db.demo_seed_manifests.rows[0]["demo_seed"] = "foreign"
        with self.assertRaisesRegex(ValueError, "ownership"):
            self.upgrade()
        self.db.demo_seed_manifests.rows[0] = {**self.manifest, "recruitment": {}}
        self.upgrade()
        self.assertEqual(self.db.writes, 0)


if __name__ == "__main__":
    unittest.main()
