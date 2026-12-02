"""Participant statements expose agreed amounts without internal platform margins."""
from copy import deepcopy
from datetime import datetime, timezone
import os
import unittest
from unittest.mock import MagicMock

os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/financial_projection_test")
os.environ.setdefault("JWT_SECRET", "synthetic-financial-projection-test-secret")

from fastapi import HTTPException
from app.recruitment.core import booking_view, quote_view
from app.recruitment.finance import statement


class FinancialProjectionTests(unittest.TestCase):
    def setUp(self):
        stamp = datetime.now(timezone.utc)
        self.quote = {
            "_id": "quote", "booking_id": "booking", "policy_id": "private-policy", "mode": "test",
            "currency": "INR", "currency_decimals": 2, "created_at": stamp, "approved_at": stamp,
            "base_fee_minor": 100000, "company_fee_minor": 10000, "company_tax_minor": 1800,
            "company_total_minor": 111800, "commission_minor": 10000, "interviewer_tax_minor": 1800,
            "withholding_minor": 1000, "interviewer_net_minor": 87200,
            "tax_notes": "INTERNAL margin and commission assumptions", "service_code": "DEMO",
            "customer_snapshot": {"name": "Company", "state_code": "24"},
            "service_description": "Backend interview",
            "policy_snapshot": {"reverse_charge": False, "tax_applicability_reviewed": False,
                                "supplier_legal_name": "Platform"},
        }
        self.booking = {
            "_id": "booking", "quote_id": "quote", "org_id": "company", "org_name": "Company",
            "candidate_user_id": "candidate", "candidate_email": "candidate@example.com",
            "interviewer_id": "expert", "status": "reviewed",
            "finance": {"collection_status": "test_paid", "collected_minor": 111800, "refunded_minor": 0,
                        "payout_status": "test_paid", "paid_out_minor": 87200},
        }
        self.owner = {"_id": "owner", "email": "owner@example.com"}
        self.expert = {"_id": "expert", "email": "expert@example.com"}
        self.admin = {"_id": "operator", "email": "admin@example.com", "recruitment_admin": True}
        self.candidate = {"_id": "candidate", "email": "candidate@example.com"}
        collections = {name: MagicMock() for name in ["recruitment_bookings", "recruitment_quotes", "recruitment_memberships", "recruitment_ledger"]}
        collections["recruitment_bookings"].find_one.return_value = self.booking
        collections["recruitment_quotes"].find_one.return_value = self.quote
        collections["recruitment_memberships"].find_one.return_value = {"role": "owner"}
        events = [{"_id": operation, "action": operation, "mode": "test", "amount_minor": amount,
                   "currency": "INR", "currency_decimals": 2, "created_at": stamp, "interviewer_id": "expert"}
                  for operation, amount in [("collect", 111800), ("payout", 87200)]]
        collections["recruitment_ledger"].find.return_value.sort.return_value.skip.return_value.limit.return_value = events
        self.db = MagicMock()
        self.db.__getitem__.side_effect = collections.__getitem__
        for name, collection in collections.items():
            setattr(self.db, name, collection)

    def test_company_gets_bundled_subtotal_tax_total_without_payout_or_margin(self):
        result = booking_view(self.db, self.booking, self.owner)
        self.assertEqual(result["quote"]["company_subtotal_minor"], 110000)
        self.assertEqual(result["quote"]["company_tax_minor"], 1800)
        self.assertEqual(result["quote"]["company_total_minor"], 111800)
        self.assertEqual(result["finance"], {"collection_status": "test_paid", "collected_minor": 111800, "refunded_minor": 0})
        for field in ["base_fee_minor", "company_fee_minor", "commission_minor", "interviewer_net_minor", "policy_id"]:
            self.assertNotIn(field, result["quote"])
        self.assertNotIn("INTERNAL", result["quote"]["tax_notes"])

    def test_interviewer_gets_agreed_compensation_and_truthful_deductions(self):
        result = booking_view(self.db, self.booking, self.expert)
        quote = result["quote"]
        self.assertEqual(quote["interviewer_compensation_minor"], 90000)
        self.assertEqual(quote["interviewer_compensation_minor"] - quote["interviewer_tax_minor"] - quote["withholding_minor"], quote["interviewer_net_minor"])
        self.assertEqual(result["finance"], {"payout_status": "test_paid", "paid_out_minor": 87200})
        for field in ["base_fee_minor", "company_fee_minor", "commission_minor", "company_total_minor", "policy_id"]:
            self.assertNotIn(field, quote)
        self.assertNotIn("INTERNAL", quote["tax_notes"])

    def test_only_nonparticipant_admin_retains_complete_original_breakdown(self):
        before = deepcopy(self.quote)
        admin = quote_view(self.quote, "admin")
        for field in ["base_fee_minor", "company_fee_minor", "commission_minor", "tax_notes", "policy_id"]:
            self.assertEqual(admin[field], self.quote[field])
        self.assertEqual(self.quote, before)
        participant_admin = booking_view(self.db, self.booking, {**self.expert, "recruitment_admin": True})
        self.assertEqual(participant_admin["quote"]["audience"], "interviewer")
        self.assertNotIn("commission_minor", participant_admin["quote"])

    def test_statements_keep_role_appropriate_totals_events_and_test_notice(self):
        for user, audience, events in [(self.owner, "company", ["collect"]), (self.expert, "interviewer", ["payout"]), (self.admin, "admin", ["collect", "payout"])]:
            with self.subTest(audience=audience):
                result = statement("booking", self.db, user)
                self.assertEqual(result["audience"], audience)
                self.assertEqual([event["action"] for event in result["events"]], events)
                self.assertFalse(result["valid_tax_invoice"])
                self.assertEqual(result["mode"], "test")
                self.assertNotIn("policy_snapshot", result["quote"])

    def test_candidate_and_read_only_team_cannot_open_financial_statements(self):
        for role in ["candidate", "viewer", "college", "invitee"]:
            with self.subTest(role=role), self.assertRaises(HTTPException):
                quote_view(self.quote, role)
        candidate = booking_view(self.db, self.booking, self.candidate)
        self.assertNotIn("quote", candidate)
        with self.assertRaises(HTTPException) as caught:
            statement("booking", self.db, self.candidate)
        self.assertEqual(caught.exception.status_code, 404)
        self.db.recruitment_memberships.find_one.return_value = {"role": "viewer"}
        with self.assertRaises(HTTPException) as caught:
            statement("booking", self.db, self.owner)
        self.assertEqual(caught.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
