"""Money, consent and recruitment input boundaries; live transactions have a separate runner."""
from datetime import datetime, timedelta, timezone
import unittest

from fastapi import HTTPException
from pydantic import ValidationError

from app.recruitment.finance import calculate, rate
from app.recruitment.schemas import Acceptance, Assignment, Opening, Pricing, Rating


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
        body = {"version": 0, "interviewer_id": "expert", "start": start,
                "end": start + timedelta(minutes=30), "meeting_url": "https://meet.example.com/room"}
        Assignment(**body)
        for overrides in [{"start": start.replace(tzinfo=None)}, {"end": start},
                          {"meeting_url": "javascript:alert(1)"},
                          {"meeting_url": "https://user:password@example.com"}]:
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                Assignment(**{**body, **overrides})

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
