"""Versioned pilot policies; deployment details are supplied by the operator."""
import os
from datetime import datetime, timezone

from fastapi import HTTPException

TERMS_VERSION = "2026-11-29.1"
PRIVACY_VERSION = "2026-11-29.1"


def public_policies():
    def setting(name):
        return os.getenv("POLICY_" + name, "").strip()

    details = {
        "operator_name": setting("OPERATOR_NAME"),
        "operator_address": setting("OPERATOR_ADDRESS"),
        "support_email": setting("SUPPORT_EMAIL"),
        "privacy_email": setting("PRIVACY_EMAIL"),
        "grievance_email": setting("GRIEVANCE_EMAIL"),
        "eligibility_text": setting("ELIGIBILITY_TEXT"),
        "retention_text": setting("RETENTION_TEXT"),
    }
    return {
        "terms_version": TERMS_VERSION,
        "privacy_version": PRIVACY_VERSION,
        "effective_date": "2026-11-29",
        "finance_mode": "test",
        "live_payments_enabled": False,
        **details,
        "operator_details_complete": all(details[name] for name in (
            "operator_name", "operator_address", "support_email", "privacy_email", "grievance_email",
            "eligibility_text", "retention_text",
        )),
    }


def signup_acceptance(body):
    if body.accepted_terms is not True:
        raise HTTPException(422, "Please agree to the Terms and read the Privacy Notice before creating an account.")
    if body.terms_version != TERMS_VERSION or body.privacy_version != PRIVACY_VERSION:
        raise HTTPException(409, "The policies changed. Reload the signup page, review them, and agree again.")
    return {
        "terms_version": TERMS_VERSION,
        "privacy_version": PRIVACY_VERSION,
        "accepted_at": datetime.now(timezone.utc),
        "source": "signup",
    }
