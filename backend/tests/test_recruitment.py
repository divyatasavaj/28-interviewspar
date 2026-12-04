"""Money, consent and recruitment input boundaries; live transactions have a separate runner."""
from datetime import datetime, timedelta, timezone
import os
import unittest

from fastapi import HTTPException
from pydantic import ValidationError

# These pure boundary checks must not load a personal Atlas URI from .env when
# run on their own. The local URI is never queried by these tests.
os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/recruitment_unit")
os.environ.setdefault("JWT_SECRET", "test-only-recruitment-boundary-key-with-enough-entropy")

from app.recruitment.finance import calculate, rate
from app.recruitment.schemas import Acceptance, Assignment, Opening, Pricing, Rating
from app.recruitment.core import booking_view, disclosed_decision, require_booking_staff, role_for_booking


def policy(**overrides):
    return Pricing(**{
        "name": "Explicit synthetic assumptions", "base_fee_minor": 10001,
        "company_fee_type": "bps", "company_fee_value": 1250,
        "commission_type": "fixed", "commission_value": 501,
        "company_tax_basis": "company_fee", "company_tax_bps": None,
        "tax_notes": "Test assumptions only; actual tax treatment needs review.",
        **overrides,
    })


class RecruitmentBoundaryTests(unittest.TestCase):
    def test_administrator_participant_scope_still_allows_their_interview_actions(self):
        user = {"_id": "person", "email": "person@example.com", "email_verified": True, "recruitment_admin": True}
        self.assertEqual(role_for_booking(None, {"candidate_user_id": "person"}, user), "candidate")
        self.assertEqual(role_for_booking(None, {"candidate_user_id": None, "candidate_email": "person@example.com"}, user), "invitee")
        self.assertEqual(role_for_booking(None, {"candidate_user_id": "other", "interviewer_id": "person"}, user), "interviewer")
        self.assertEqual(role_for_booking(None, {"candidate_user_id": "other", "interviewer_id": "expert"}, user), "admin")

    def test_participants_cannot_use_admin_privilege_to_approve_their_own_company_review(self):
        for field in ["candidate_user_id", "interviewer_id"]:
            with self.subTest(field=field), self.assertRaises(HTTPException) as caught:
                require_booking_staff(None, {field: "person"}, {"_id": "person", "recruitment_admin": True})
            self.assertEqual(caught.exception.status_code, 403)

    def test_released_decisions_stay_with_their_released_feedback_for_candidates_and_colleges(self):
        booking = {
            "candidate_user_id": "candidate", "candidate_email": "candidate@example.com",
            "org_id": "company", "college_id": "college", "college_consent": True,
            "release_to_college": True, "status": "reviewed", "decision": "reject",
            "evaluation": {"revision": 2, "internal_notes": "private"},
            "released_evaluation": {"revision": 1}, "released_decision": "shortlist",
        }
        candidate = booking_view(None, booking, {"_id": "candidate", "recruitment_admin": True})
        self.assertEqual(candidate["access"], "candidate")
        self.assertEqual(candidate["evaluation"], {"revision": 1})
        self.assertEqual(candidate["decision"], "shortlist")
        self.assertNotIn("evaluation_history", candidate)
        self.assertNotIn("release_to_college", candidate)
        staff = booking_view(None, booking, {"_id": "operator", "recruitment_admin": True})
        self.assertEqual(staff["released_evaluation_revision"], 1)
        self.assertTrue(staff["release_to_college"])
        self.assertFalse(staff["feedback_up_to_date"])
        same_revision = {**booking, "evaluation": {"revision": 1}}
        self.assertFalse(booking_view(None, same_revision, {"_id": "operator", "recruitment_admin": True})["feedback_up_to_date"])
        same_revision["decision"] = "shortlist"
        self.assertTrue(booking_view(None, same_revision, {"_id": "operator", "recruitment_admin": True})["feedback_up_to_date"])

        class Memberships:
            def find_one(self, query, **kwargs):
                from app.recruitment.core import key
                return {"role": "owner"} if query["_id"] == key("college", "coordinator") else None
        class Database:
            recruitment_memberships = Memberships()
        college = booking_view(Database(), booking, {"_id": "coordinator"})
        self.assertEqual(college["access"], "college")
        self.assertEqual(college["evaluation"], {"revision": 1})
        self.assertEqual(college["decision"], "shortlist")
        booking["release_to_college"] = False
        hidden = booking_view(Database(), booking, {"_id": "coordinator"})
        self.assertIsNone(hidden["evaluation"])
        self.assertEqual(hidden["decision"], "pending")

    def test_legacy_outcomes_need_evidence_that_they_predated_the_matching_release(self):
        released_at = datetime.now(timezone.utc)
        booking = {"decision": "shortlist", "evaluation": {"revision": 1}, "released_evaluation": {"revision": 1},
                   "decision_at": released_at - timedelta(minutes=1), "released_at": released_at}
        self.assertEqual(disclosed_decision(booking), "shortlist")
        self.assertEqual(disclosed_decision({**booking, "decision_at": released_at + timedelta(minutes=1)}), "pending")
        self.assertEqual(disclosed_decision({**booking, "evaluation": {"revision": 2}}), "pending")
        self.assertEqual(disclosed_decision({"decision": "hire"}), "pending")

    def test_minor_unit_rounding_is_half_up_without_floating_point(self):
        self.assertEqual(rate(1, 5000), 1)
        self.assertEqual(rate(1, 4999), 0)
        self.assertEqual(rate(100000000, 9999), 99990000)
        values = calculate(policy().model_dump())
        self.assertEqual(values["company_fee_minor"], 1250)
        self.assertEqual(values["company_total_minor"], 11251)
        self.assertEqual(values["interviewer_net_minor"], 9500)

    def test_tax_bases_and_worker_deductions_are_explicit(self):
        data = policy(company_tax_bps=1000, interviewer_tax_bps=1000, withholding_bps=100).model_dump()
        fees_only = calculate(data)
        all_service = calculate({**data, "company_tax_basis": "service_total"})
        self.assertEqual(fees_only["company_tax_minor"], 125)
        self.assertEqual(all_service["company_tax_minor"], 1125)
        self.assertEqual(fees_only["interviewer_net_minor"], 9350)

    def test_unknown_tax_is_distinct_from_a_configured_zero_rate(self):
        self.assertIsNone(policy().company_tax_bps)
        self.assertEqual(policy(company_tax_bps=0).company_tax_bps, 0)

    def test_deductions_cannot_create_negative_interviewer_compensation(self):
        with self.assertRaises(HTTPException) as caught:
            calculate(policy(commission_value=10002).model_dump())
        self.assertEqual(caught.exception.status_code, 422)

    def test_money_rejects_fractional_minor_units_booleans_negative_and_live_mode(self):
        for overrides in [{"base_fee_minor": 1.5}, {"base_fee_minor": True},
                          {"commission_value": -1}, {"mode": "live"},
                          {"company_fee_value": 10001}, {"currency_decimals": 3}]:
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                policy(**overrides)

    def test_currency_precision_supports_later_expansion(self):
        self.assertEqual(policy(currency="JPY", currency_decimals=0).currency_decimals, 0)
        self.assertEqual(policy(currency="KWD", currency_decimals=3).currency_decimals, 3)

    def test_consent_is_required_and_unknown_privilege_fields_are_rejected(self):
        for body in [{}, {"consent": False}, {"consent": True, "recruitment_admin": True}]:
            with self.subTest(body=body), self.assertRaises(ValidationError):
                Acceptance(**body)

    def test_schedule_requires_aware_ordered_times_and_https_without_credentials(self):
        start = datetime.now(timezone.utc) + timedelta(days=1)
        body = {"version": 0, "allocation_id": "accepted-batch", "start": start,
                "end": start + timedelta(minutes=30), "meeting_url": "https://meet.example.com/room"}
        Assignment(**body)
        for overrides in [{"start": start.replace(tzinfo=None)}, {"end": start},
                          {"meeting_url": "javascript:alert(1)"},
                          {"meeting_url": "https://user:password@example.com"}]:
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                Assignment(**{**body, **overrides})
        with self.assertRaises(ValidationError):
            Assignment(**{**body, "interviewer_id": "arbitrary-expert"})

    def test_evidence_is_required_even_when_a_criterion_was_not_observed(self):
        self.assertIsNone(Rating(criterion_id="api", evidence="Not observed in the agreed interview.").score)
        for body in [{"score": 4, "evidence": ""}, {"score": 2.5, "evidence": "Useful evidence text"}]:
            with self.subTest(body=body), self.assertRaises(ValidationError):
                Rating(criterion_id="api", **body)

    def test_custom_openings_require_unique_job_related_criteria(self):
        criterion = {"id": "custom", "label": "Specialist reasoning", "guidance": "Observe a job-relevant example.", "max_score": 7}
        body = {"title": "New specialist role", "domain": "Custom domain", "experience": "Relevant experience",
                "skills": ["Custom skill"], "description": "A sufficiently detailed custom role description.", "criteria": [criterion]}
        self.assertEqual(Opening(**body).criteria[0].max_score, 7)
        with self.assertRaises(ValidationError):
            Opening(**{**body, "criteria": [criterion, criterion]})


if __name__ == "__main__":
    unittest.main()
