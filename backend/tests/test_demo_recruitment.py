"""Synthetic seed invariants; no external service or live database is used."""
import os
os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017")
os.environ.setdefault("JWT_SECRET", "synthetic-demo-recruitment-tests")

from copy import deepcopy
from datetime import datetime, timezone
import unittest

from bson import ObjectId
from app.demo_data.recruitment import DEMO_SEED, seed_recruitment
from app.recruitment.core import booking_view, key
from app.recruitment.interviews import fits
from app.recruitment.schemas import Opening, Pricing, Professional


class Collection:
    def __init__(self):
        self.docs = []

    def insert_many(self, documents, **kwargs):
        self.docs.extend(deepcopy(documents))

    def find_one(self, query, *args, **kwargs):
        return next((deepcopy(row) for row in self.docs if all(row.get(field) == value for field, value in query.items())), None)


class Database(dict):
    def __missing__(self, name):
        self[name] = Collection()
        return self[name]

    def __getattr__(self, name):
        return self[name]


class DemoRecruitmentTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc)
        self.users = {role: {"_id": ObjectId(), "name": "DEMO " + role,
                            "email": "demo." + role + "@example.com", "email_verified": role != "unverified"}
                      for role in ("student", "candidate", "interviewer", "company", "college", "admin", "teammate", "expert_pending", "unverified")}
        self.db = Database()
        self.summary = seed_recruitment(self.db, self.users, self.now, include_edge_cases=True)

    def booking(self, scenario):
        return self.db.recruitment_bookings.find_one({"_id": self.summary["booking_ids"][scenario]})

    def test_default_client_story_is_small_connected_and_has_no_edge_case_noise(self):
        db = Database()
        summary = seed_recruitment(db, self.users, self.now)
        self.assertEqual(len(db.recruitment_openings.docs), 1)
        self.assertEqual(len(db.recruitment_bookings.docs), 5)
        self.assertEqual(db.recruitment_cases.docs, [])
        self.assertEqual(set(summary["booking_ids"]), {"invitation", "awaiting_assignment", "scheduled", "released", "college_feedback"})
        for row in db.recruitment_bookings.docs:
            self.assertEqual(row["org_id"], summary["company_id"])
            self.assertIn(row["job_id"], summary["opening_ids"])
            self.assertNotIn("DEMO", row["round_label"])
            if row["status"] == "scheduled":
                self.assertGreater(row["start"], self.now)
        shared = db.recruitment_bookings.find_one({"_id": summary["booking_ids"]["college_feedback"]})
        self.assertTrue(shared["release_to_college"])
        self.assertEqual(shared["released_decision"], "shortlist")

    def test_all_rows_are_marked_and_public_inputs_validate(self):
        for collection in self.db.values():
            self.assertTrue(all(row["demo_seed"] == DEMO_SEED for row in collection.docs))
        for collection, model in [("recruitment_openings", Opening), ("recruitment_pricing", Pricing), ("recruitment_professionals", Professional)]:
            for row in self.db[collection].docs:
                model.model_validate({field: row[field] for field in model.model_fields})
        self.assertEqual(self.summary["counts"]["recruitment_bookings"], 10)

    def test_released_feedback_is_safe_and_private_feedback_stays_hidden(self):
        candidate = self.users["candidate"]
        released = booking_view(self.db, self.booking("released"), candidate)
        self.assertEqual(released["evaluation"]["revision"], 1)
        self.assertEqual(released["decision"], "shortlist")
        self.assertNotIn("internal_notes", released["evaluation"])
        self.assertNotIn("quote", released)
        private = booking_view(self.db, self.booking("private"), candidate)
        self.assertIsNone(private["evaluation"])
        self.assertEqual(private["decision"], "pending")
        self.assertTrue(self.booking("private")["evaluation"]["internal_notes"].startswith("Company-only note"))

    def test_college_gets_consented_feedback_without_meeting_or_internal_notes(self):
        view = booking_view(self.db, self.booking("disputed"), self.users["college"])
        self.assertEqual(view["access"], "college")
        self.assertIsNotNone(view["evaluation"])
        self.assertNotIn("meeting_url", view)
        self.assertNotIn("internal_notes", view["evaluation"])
        student = self.db.recruitment_students.docs[0]
        self.assertTrue(student["share_with_employers"])
        self.assertEqual(student["screening"], "passed")

    def test_finance_is_test_only_and_balances_match_ledger(self):
        for quote in self.db.recruitment_quotes.docs:
            self.assertEqual(quote["mode"], "test")
            self.assertLess(quote["approved_at"], self.now)
            booking = self.db.recruitment_bookings.find_one({"_id": quote["booking_id"]})
            if booking.get("accepted_at"):
                self.assertLess(quote["approved_at"], booking["accepted_at"])
        for booking in self.db.recruitment_bookings.docs:
            entries = [row for row in self.db.recruitment_ledger.docs if row["booking_id"] == booking["_id"]]
            for action, field in [("collect", "collected_minor"), ("refund", "refunded_minor"), ("payout", "paid_out_minor")]:
                self.assertEqual(sum(row["amount_minor"] for row in entries if row["action"] == action), booking["finance"][field])
            self.assertTrue(all(row["mode"] == "test" for row in entries))
        disputed = self.booking("disputed")
        self.assertEqual(disputed["status"], "reviewed")
        self.assertEqual(disputed["finance"]["collection_status"], "test_paid")
        self.assertEqual(disputed["finance"]["paid_out_minor"], 0)
        self.assertTrue(self.db.recruitment_cases.find_one({"booking_id": disputed["_id"], "status": "open"}))

    def test_appointments_fit_professional_availability_and_dont_overlap(self):
        expert_id = str(self.users["interviewer"]["_id"])
        expert = self.db.recruitment_professionals.find_one({"_id": expert_id})
        occupied = [row for row in self.db.recruitment_bookings.docs if row["status"] in {"offered", "scheduled", "in_progress"}]
        for row in occupied:
            self.assertTrue(fits(expert["availability"], row["start"], row["end"]))
            if row["status"] != "offered":
                self.assertLess(row["accepted_at"], self.now)
        for index, row in enumerate(occupied):
            for other in occupied[index + 1:]:
                self.assertFalse(row["start"] < other["end"] and row["end"] > other["start"])

    def test_template_and_notifications_do_not_copy_private_candidate_data(self):
        template = self.db.recruitment_templates.docs[0]
        self.assertEqual(template["opening"]["partner_college_ids"], [])
        self.assertNotIn("candidate_email", template["opening"])
        for notification in self.db.recruitment_notifications.docs:
            self.assertEqual(notification["email_state"], "suppressed")
            self.assertNotIn("meeting_url", notification)
            self.assertNotIn("evaluation", notification)
        for membership in self.db.recruitment_memberships.docs:
            self.assertEqual(membership["_id"], key(membership["org_id"], membership["user_id"]))


if __name__ == "__main__":
    unittest.main()
