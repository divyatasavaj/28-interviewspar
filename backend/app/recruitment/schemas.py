from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StrictBool, field_validator, model_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Window(Input):
    start: datetime
    end: datetime

    @model_validator(mode="after")
    def ordered(self):
        if self.start.tzinfo is None or self.end.tzinfo is None or self.start >= self.end:
            raise ValueError("Use timezone-aware start/end times with end after start")
        return self


class Organization(Input):
    name: str = Field(min_length=2, max_length=160)
    kind: Literal["company", "college"]
    website: str = Field(default="", max_length=300)
    legal_name: str = Field(default="", max_length=200)
    address: str = Field(default="", max_length=1000)
    gstin: str = Field(default="", max_length=15)
    state_code: str = Field(default="", max_length=10)

    @field_validator("website")
    @classmethod
    def website_url(cls, value):
        return https_url(value) if value else ""


class OrganizationCreate(Organization):
    registration_application: StrictBool = False
    review_message: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def application_evidence(self):
        if self.registration_application and len(self.review_message) < 20:
            raise ValueError("Explain who you represent in 20–2000 characters for platform review.")
        return self


def https_url(value):
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Use an HTTPS URL without embedded credentials")
    return value


class TeamInvitation(Input):
    email: EmailStr
    role: Literal["recruiter", "viewer"]


class OrganizationUpdate(Organization):
    version: int = Field(ge=0)


class Acceptance(Input):
    token: str | None = Field(default=None, min_length=32, max_length=128)
    consent: Literal[True]
    availability: list[Window] = Field(default_factory=list, max_length=24)
    share_with_employers: bool = False


class Criterion(Input):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,60}$")
    label: str = Field(min_length=2, max_length=120)
    guidance: str = Field(min_length=5, max_length=1000)
    max_score: int = Field(strict=True, ge=1, le=100)


class Opening(Input):
    title: str = Field(min_length=2, max_length=160)
    domain: str = Field(min_length=2, max_length=80)
    experience: str = Field(min_length=2, max_length=200)
    skills: list[str] = Field(min_length=1, max_length=30)
    description: str = Field(min_length=20, max_length=10000)
    instructions: str = Field(default="", max_length=4000)
    criteria: list[Criterion] = Field(min_length=1, max_length=12)
    partner_college_ids: list[str] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def unique_criteria(self):
        if len({row.id for row in self.criteria}) != len(self.criteria):
            raise ValueError("Criterion IDs must be unique")
        if any(not skill.strip() or len(skill) > 100 for skill in self.skills):
            raise ValueError("Enter skill names of 1–100 characters")
        return self


class Candidate(Input):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    round_label: str = Field(default="Technical round", min_length=1, max_length=100)


class OpeningUpdate(Opening):
    version: int = Field(ge=0)


class CandidateImport(Input):
    candidates: list[Candidate] = Field(min_length=1, max_length=100)


class Student(Input):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr


class Screening(Input):
    version: int = Field(ge=0)
    outcome: Literal["passed", "not_selected", "pending"]
    note: str = Field(min_length=5, max_length=2000)


class Referral(Input):
    student_id: str
    round_label: str = Field(default="Technical round", min_length=1, max_length=100)


class Professional(Input):
    headline: str = Field(min_length=5, max_length=200)
    experience_years: int = Field(strict=True, ge=0, le=60)
    expertise: list[str] = Field(min_length=1, max_length=20)
    professional_url: str = Field(max_length=300)
    evidence: str = Field(min_length=30, max_length=4000)
    availability: list[Window] = Field(default_factory=list, max_length=24)

    @field_validator("professional_url")
    @classmethod
    def professional_link(cls, value):
        return https_url(value)

    @field_validator("expertise")
    @classmethod
    def expertise_names(cls, value):
        if any(not item.strip() or len(item) > 80 for item in value):
            raise ValueError("Use expertise names of 1–80 characters")
        return list(dict.fromkeys(item.strip() for item in value))


class Availability(Input):
    availability: list[Window] = Field(max_length=24)


class CandidateAvailability(Availability):
    version: int = Field(ge=0)
    availability: list[Window] = Field(min_length=1, max_length=24)


class Verification(Input):
    status: Literal["approved", "rejected", "suspended"]
    note: str = Field(min_length=10, max_length=2000)


class OrganizationReview(Verification):
    version: int = Field(ge=0)


class Assignment(Window):
    version: int = Field(ge=0)
    allocation_id: str = Field(min_length=1, max_length=128)
    meeting_url: str = Field(max_length=2000)

    @field_validator("meeting_url")
    @classmethod
    def meeting_link(cls, value):
        return https_url(value)


class Action(Input):
    version: int = Field(ge=0)
    action: Literal["accept_offer", "decline_offer", "cancel", "join", "no_show",
                    "request_correction", "review", "release_feedback", "shortlist", "hold",
                    "reject", "hire", "close_opening"]
    note: str = Field(default="", max_length=2000)
    conflict_clear: bool = False
    release_to_college: bool = False


class Rating(Input):
    criterion_id: str
    score: int | None = Field(default=None, strict=True, ge=0)
    evidence: str = Field(min_length=10, max_length=3000)


class Evaluation(Input):
    version: int = Field(ge=0)
    ratings: list[Rating] = Field(min_length=1, max_length=12)
    strengths: str = Field(min_length=10, max_length=3000)
    improvements: str = Field(min_length=10, max_length=3000)
    recommendation: Literal["advance", "hold", "do_not_advance"]
    internal_notes: str = Field(default="", max_length=3000)


class Pricing(Input):
    name: str = Field(min_length=2, max_length=120)
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    currency_decimals: int = Field(default=2, strict=True, ge=0, le=3)
    base_fee_minor: int = Field(strict=True, ge=0, le=100000000)
    company_fee_type: Literal["fixed", "bps"]
    company_fee_value: int = Field(strict=True, ge=0, le=100000000)
    commission_type: Literal["fixed", "bps"]
    commission_value: int = Field(strict=True, ge=0, le=100000000)
    company_tax_bps: int | None = Field(default=None, strict=True, ge=0, le=10000)
    company_tax_basis: Literal["company_fee", "service_total"]
    interviewer_tax_bps: int | None = Field(default=None, strict=True, ge=0, le=10000)
    withholding_bps: int | None = Field(default=None, strict=True, ge=0, le=10000)
    tax_notes: str = Field(min_length=10, max_length=2000)
    service_code: str = Field(default="", max_length=30)
    supplier_legal_name: str = Field(default="", max_length=200)
    supplier_address: str = Field(default="", max_length=1000)
    supplier_gstin: str = Field(default="", max_length=15)
    supplier_state_code: str = Field(default="", max_length=10)
    reverse_charge: bool = False
    tax_applicability_reviewed: bool = False
    mode: Literal["test"] = "test"

    @model_validator(mode="after")
    def bounded_rates(self):
        if self.currency == "INR" and self.currency_decimals != 2:
            raise ValueError("INR amounts use paise, with two decimal places")
        for kind, value in [(self.company_fee_type, self.company_fee_value),
                            (self.commission_type, self.commission_value)]:
            if kind == "bps" and value > 10000:
                raise ValueError("Percentage rates cannot exceed 10000 basis points")
        return self


class Quote(Input):
    version: int = Field(ge=0)
    policy_id: str


class QuoteApproval(Input):
    version: int = Field(ge=0)


class FinancialEvent(Input):
    idempotency_key: str = Field(min_length=8, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    action: Literal["collect", "collection_failed", "refund", "payout", "payout_failed"]
    amount_minor: int | None = Field(default=None, strict=True, ge=1, le=1000000000)
    note: str = Field(min_length=5, max_length=2000)
    mode: Literal["test"] = "test"


class Case(Input):
    booking_id: str
    kind: Literal["complaint", "dispute", "refund_request"]
    message: str = Field(min_length=10, max_length=4000)


class Resolution(Input):
    version: int = Field(ge=0)
    status: Literal["resolved", "dismissed"]
    note: str = Field(min_length=10, max_length=3000)
