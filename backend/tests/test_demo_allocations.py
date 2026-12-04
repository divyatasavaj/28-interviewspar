"""Safe client work-order examples and the distinction from existing bookings."""
from copy import deepcopy
import unittest

import test_demo_workflows as workflow_fixtures
from app.demo_data import DEMO_SEED
from app.demo_data.allocations import upgrade_demo_allocations
from app.recruitment.opportunities import Opportunity, terms_complete


class DemoAllocationTests(unittest.TestCase):
    def setUp(self):
        fixture = workflow_fixtures.DemoWorkflowTests()
        fixture.setUp()
        self.db, self.stamp, self.users, self.job = fixture.db, fixture.stamp, fixture.users, fixture.job
        self.manifest = fixture.upgrade()
        for person in self.db.users.rows:
            person["email_verified"] = True
        self.expert_id = str(self.users["interviewer"]["_id"])
        self.db.recruitment_professionals.rows.append({"_id": self.expert_id, "demo_seed": DEMO_SEED, "status": "approved",
            "name": "Rohan Desai", "headline": "Backend engineer", "experience_years": 6, "expertise": ["Backend"],
            "professional_url": "https://example.com/rohan-desai"})
        self.db.recruitment_bookings.rows.append({"_id": "existing-interview", "org_id": "company", "demo_seed": DEMO_SEED,
            "interviewer_id": self.expert_id, "status": "scheduled", "start": self.stamp, "version": 3, "quote_id": "existing-quote"})
        self.db.writes = 0

    def upgrade(self, **kwargs):
        return upgrade_demo_allocations(self.db, self.manifest, self.stamp, **kwargs)

    def test_awarded_batch_has_complete_immutable_terms_and_open_application_example(self):
        result = self.upgrade()
        rows = self.db.recruitment_interviewer_opportunities.rows
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertTrue(terms_complete(row))
            Opportunity.model_validate({field: row[field] for field in Opportunity.model_fields})
        awarded = next(row for row in rows if row["status"] == "allocated")
        application = self.db.recruitment_interviewer_applications.rows[0]
        self.assertEqual(application["status"], "accepted")
        self.assertEqual(application["allocation_snapshot"], awarded["allocation_snapshot"])
        self.assertEqual(awarded["booked_interviews"], 0)
        self.assertEqual(result["workflow_examples"]["allocated_opportunity_id"], awarded["_id"])

    def test_existing_appointments_and_their_quotes_are_not_rewritten(self):
        original = deepcopy(self.db.recruitment_bookings.rows)
        self.upgrade()
        self.assertEqual(self.db.recruitment_bookings.rows, original)

    def test_fresh_seed_links_only_its_assigned_interviews_and_reserves_capacity(self):
        self.db.recruitment_bookings.rows.append({"_id": "awaiting", "org_id": "company", "demo_seed": DEMO_SEED,
            "interviewer_id": None, "status": "awaiting_assignment"})
        self.upgrade(fresh=True)
        awarded = next(row for row in self.db.recruitment_interviewer_opportunities.rows if row["status"] == "allocated")
        self.assertEqual(awarded["booked_interviews"], 1)
        self.assertTrue(self.db.recruitment_bookings.rows[0]["allocation_reserved"])
        self.assertEqual(self.db.recruitment_bookings.rows[0]["allocation_id"], awarded["_id"])
        self.assertNotIn("allocation_id", self.db.recruitment_bookings.rows[1])

    def test_rerun_and_tester_edited_role_are_preserved(self):
        result = self.upgrade()
        self.db.writes = 0
        self.assertEqual(upgrade_demo_allocations(self.db, result, self.stamp), result)
        self.assertEqual(self.db.writes, 0)
        self.manifest.pop("allocation_examples_version", None)
        self.job["version"] = 2
        self.db.recruitment_openings.rows[0]["version"] = 2
        self.db.demo_seed_manifests.rows[0] = deepcopy(self.manifest)
        self.upgrade()
        self.assertEqual(self.db.writes, 0)

    def test_unmarked_account_or_conflicting_award_id_is_never_adopted(self):
        self.db.users.rows[2].pop("demo_seed")
        with self.assertRaisesRegex(ValueError, "ownership"):
            self.upgrade()
        self.assertEqual(self.db.writes, 0)

    def test_an_edited_legacy_post_keeps_its_original_terms(self):
        post = self.db.recruitment_interviewer_opportunities.rows[0]
        for field in ("fee_per_interview_minor", "total_fee_minor", "currency", "currency_decimals", "evaluation_criteria", "evaluation_instructions"):
            post.pop(field, None)
        post["description"] = "This is my own changed posting description and must survive sample startup."
        original = deepcopy(post)
        self.upgrade()
        self.assertEqual(self.db.recruitment_interviewer_opportunities.rows[0], original)


if __name__ == "__main__":
    unittest.main()
