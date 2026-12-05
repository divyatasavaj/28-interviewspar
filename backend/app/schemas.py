from typing import Any, Literal, Optional

from pydantic import BaseModel, EmailStr, Field, StrictBool, field_validator


# ── Auth ──

WorkspaceIntent = Literal["learner", "company", "college", "interviewer"]


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str
    workspace_intent: WorkspaceIntent = "learner"
    accepted_terms: StrictBool = False
    terms_version: str = Field(default="", max_length=80)
    privacy_version: str = Field(default="", max_length=80)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Name cannot be blank")
        return value.strip()

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must be 72 bytes or less")
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str | None = None
    mfa_required: bool = False
    enrollment_required: bool = False
    challenge_token: str | None = None
    token_type: str = "bearer"


class WorkspaceOrganization(BaseModel):
    id: str
    name: str
    kind: str
    access: str
    verification: str | None = None
    registration_application: bool = False


class WorkspaceFacts(BaseModel):
    admin: bool = False
    organizations: list[WorkspaceOrganization] = Field(default_factory=list)
    professional_status: str | None = None
    has_candidate_interviews: bool = False
    has_interviewer_assignments: bool = False
    has_invitations: bool = False
    is_college_student: bool = False


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    workspace_intent: WorkspaceIntent = "learner"
    email_verified: bool = False
    resume_status: str = "none"
    target_role: Optional[str] = "Software Engineer"
    experience_level: Optional[str] = "mid"
    created_at: str
    workspace: WorkspaceFacts = Field(default_factory=WorkspaceFacts)


class UpdateProfileRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    target_role: Optional[str] = Field(default=None, max_length=120)
    experience_level: Optional[str] = Field(default=None, max_length=40)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError("Name cannot be blank")
        return value.strip() if value is not None else value


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str = Field(max_length=72)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must be 72 bytes or less")
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


# ── Resume ──


class ResumeUploadResponse(BaseModel):
    id: str
    parsed_data: dict
    summary: str


class ResumeSummaryResponse(BaseModel):
    id: str
    summary: str
    parsed_data: Optional[dict] = None


# ── Questions ──


class ReferenceData(BaseModel):
    test_cases: Optional[list[dict]] = None
    checklist: Optional[list[str]] = None
    reasoning_path: Optional[str] = None
    key_insight: Optional[str] = None


class QuestionCreate(BaseModel):
    domain: str
    difficulty: str
    type: str
    question_text: str
    reference: Optional[ReferenceData] = None


class QuestionResponse(BaseModel):
    id: str
    domain: str
    difficulty: str
    type: str
    question_text: str
    reference: Optional[dict] = None


# ── Sessions ──


class StartSessionRequest(BaseModel):
    domain: str
    round_type: str
    mode: str
    difficulty: Optional[str] = "medium"
    duration_minutes: Optional[int] = 30


class StartSessionResponse(BaseModel):
    session_id: str
    calibration_questions: list[dict]


class SessionResponse(BaseModel):
    id: str
    domain: str
    round_type: str
    mode: str
    difficulty: str
    duration_minutes: int
    status: str
    ability_profile: Optional[dict] = None
    started_at: str
    ended_at: Optional[str] = None


# ── Answers ──


class CaptureTextAnswerRequest(BaseModel):
    session_id: str
    question_id: str
    text: str


class CaptureCodeAnswerRequest(BaseModel):
    session_id: str
    question_id: str
    code: str
    keystroke_log: Optional[Any] = None


class AnswerResponse(BaseModel):
    id: str
    correctness_result: Optional[dict] = None
    fluency_score: Optional[dict] = None
    mistake_tags: Optional[list[dict]] = None
    next_question: Optional[dict] = None


# ── Reports ──


class ReportResponse(BaseModel):
    id: str
    session_id: str
    overall_level: int
    response_relevancy: float
    communication: float
    confidence: float
    pdf_url: Optional[str] = None
    generated_at: str


# ── Feedback ──


class SubmitFeedbackRequest(BaseModel):
    session_id: str
    rating: int
    comments: Optional[str] = None


class FeedbackResponse(BaseModel):
    id: str
    session_id: str
    rating: int
    comments: Optional[str] = None
    submitted_at: str


# ── Integrity ──


class IntegrityEvent(BaseModel):
    session_id: str
    type: str
    question_id: Optional[str] = None
    timestamp: Optional[str] = None
    extra: Optional[dict] = None


class IntegritySummaryResponse(BaseModel):
    session_id: str
    events: list[dict]


# ── Legacy Interview (kept for backward compat with existing UI) ──


class StartInterviewRequest(BaseModel):
    interview_type: str


class StartInterviewResponse(BaseModel):
    session_id: str
    question: str


class AnswerRequest(BaseModel):
    session_id: str
    answer: str


class AnswerSimpleResponse(BaseModel):
    question: Optional[str] = None
    status: str
    confidence_score: Optional[int] = None
    fluency_score: Optional[float] = None


class WeakClaim(BaseModel):
    claim: str
    why_weak: str


class QAPair(BaseModel):
    question: str
    answer: str
    question_number: int


class InterviewFeedbackResponse(BaseModel):
    overall_score: int
    strengths: list[str]
    weaknesses: list[str]
    rambling_detected: bool
    weak_claims: list[WeakClaim]
    suggested_improvements: list[str]
    qa_pairs: Optional[list[QAPair]] = None
