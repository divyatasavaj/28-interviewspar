# Supported API contract

Base path `/api`; FastAPI OpenAPI is available at `/openapi.json` and `/docs`.
JSON requests use `Content-Type: application/json`. Protected routes require
`Authorization: Bearer <access_token>`. All IDs are server-owned identifiers.
Missing/invalid/revoked authentication returns 401; another user's object returns 404.

## Authentication

| Method / path | Request | Response / behavior |
| --- | --- | --- |
| `GET /api/health` | Public | API version/status; startup separately checks MongoDB |
| `POST /api/auth/signup` | `{name,email,password,accepted_terms:true,terms_version,privacy_version}` from current public policies | 201 `{access_token,token_type}`; missing agreement 422; stale policy or duplicate email 409 |
| `POST /api/auth/login` | `{email,password}` | Access token or restricted MFA challenge; invalid credentials 401 |
| `GET /api/auth/me` | Bearer | `{id,name,email,resume_status,target_role,experience_level,created_at}` |
| `PUT /api/auth/profile` | Optional `name,target_role,experience_level` | Updated user |
| `POST /api/auth/change-password` | `{old_password,new_password}` | Message and fresh `access_token`; wrong current password 400 |
| `POST /api/auth/logout` | No body | Revokes all outstanding tokens for this user |

Names must contain non-whitespace text. Passwords require 8+ characters and at most
72 UTF-8 bytes. JWTs expire after 24 hours and contain the stored token version.
Email verification and password recovery use the existing account-email routes.
Two-step and reviewed account-erasure endpoints are listed below. There is no HTTP administrator-promotion endpoint.

## Policies and private data requests

| Method / path | Request | Response / behavior |
| --- | --- | --- |
| `GET /api/policies` | Public | Current terms/privacy versions, explicitly configured operator contacts, eligibility and retention wording; finance remains test mode |
| `GET /api/policies/requests` | Bearer; optional `offset` | Only the user's private requests, 20 per page, `has_more`, `can_manage` |
| `GET /api/policies/requests?scope=all` | Platform administrator | All-user review queue, same pagination |
| `POST /api/policies/requests` | Bearer; `{kind,message}` | 201 request reference; kind access/correction/deletion/withdrawal/complaint; manual review only |
| `PATCH /api/policies/requests/{id}` | Administrator; `{version,status,response}` | Versioned requester-visible response; status in_review/resolved/declined; stale or closed requests 409 |

Signup stores a server-timed `policy_acceptance` object; it does not grant device,
AI or candidate-sharing permissions. Existing account acceptance is not inferred.
Privacy requests record manual review. A separately confirmed deletion plan can execute account erasure; exports remain manually reviewed.
Operator configuration and launch limits: [policies guide](POLICIES_AND_DATA_REQUESTS.md).

## Resume evidence and matching

| Method / path | Request | Response / flow |
| --- | --- | --- |
| `POST /api/resume/upload` | Multipart `file`; `X-Data-Consent: true` | 201 `{id,parsed_data,summary,analysis}`; extraction → normalization → evidence → MongoDB |
| `GET /api/resume/latest` | No body | Latest owned raw text, summary, analysis, uploaded_at |
| `GET /api/resume/summary` | No body | Latest summary/parsed data/analysis |
| `GET /api/resume/analysis/latest` | No body | `{resume_id,uploaded_at,analysis}` |
| `DELETE /api/resume/` | No body | Deletes all owned resumes/assessments and clears profile pointer |
| `POST /api/resume/analysis/match` | `{target_role_id}` | 201 saved role assessment |
| `POST /api/resume/analysis/job-description` | `{job_description}` | 201 saved textual coverage assessment |
| `GET /api/resume/analysis/match/latest` | Optional `mode,target_role_id` query | Latest matching owned assessment |
| `GET /api/resume/analysis/match/{assessment_id}` | ID of form `ra_` + 24 hex digits | Owned assessment |

Upload allows text PDFs and DOCX up to 10 MB, with an 11 MB total request cap
including multipart overhead. Corrupt/unreadable/scanned-only documents return
an actionable client error and are not replaced with invented candidate facts.

Role IDs: `software-engineer-sde`, `frontend-developer`, `backend-developer`,
`data-analyst`, `machine-learning-engineer`. Modes: `role`, `job_description`.
JD text must contain 40–20,000 characters. A stored assessment records its
resume/catalog/rubric identity, evidence findings, score availability, limitations,
and recommendations. Current provisional role rubrics yield null aggregate scores;
JD coverage is a textual metric. It does not establish competence or employability.

Full JD text is not retained; its hash and extracted requirements are persisted.
Resume raw text is retained with consent. Deleting resumes does not rewrite facts
already saved as questions/answers in an interview; delete those sessions separately.
The detailed assessment schema is in OpenAPI and
`backend/app/resume_intelligence/assessment_schemas.py`.

## Interview lifecycle

| Method / path | Request | Response / flow |
| --- | --- | --- |
| `GET /api/interview/domains` | Public | Domains, role presets, duration options, coding domains, and runner status |
| `POST /api/interview/demo-feedback` | Public `answer` (1–12000 chars), optional `delivery` | Stateless structure feedback, guidance, and optional numeric delivery observations. Does not save an interview or call external AI. |
| `POST /api/interview/start` | Settings below | 201 saved session and current question |
| `POST /api/interview/role-requests` | `role` (1–120 chars), optional `note` (up to 1000 chars), Bearer | 201 saved request, deduplicated per account and normalized role |
| `GET /api/interview/sessions` | Bearer | Up to 100 owned session summaries with overall_score, newest first; transcripts omitted |
| `GET /api/interview/{session_id}` | Bearer | Current session state, for reload/resume |
| `POST /api/interview/answer` | Answer below | Evaluate → atomic revision update → next question/completion |
| `POST /api/interview/{session_id}/complete` | No body | Idempotently finishes early; retains saved answers |
| `GET /api/interview/{session_id}/feedback` | Bearer | Measured partial or completed report |
| `DELETE /api/interview/{session_id}` | Bearer | Deletes owned session/answers and owned integrity rows |

Start request example (optional fields shown):

```json
{
  "name": "Practice Candidate",
  "domain": "Software Engineering",
  "experience_level": "intern",
  "persona": "technical",
  "mode": "practice",
  "duration_minutes": 15,
  "target_role": "Backend developer",
  "coding_practice": true,
  "save_consent": true,
  "allow_ai": false,
  "response_mode": "voice"
}
```

Personas: `hr`, `technical` (`tech` alias accepted). Modes: `practice`, `assessment`.
Experience levels are `intern`, `junior`, `mid` (default), `senior`, and `lead`.
Optional `duration_minutes` accepts 10, 15, or 30 and reduces the question budget.
The website defaults to 15. Omission preserves the older question count.
The browser shows an active-practice countdown, pauses it when disconnected or
confirming completion, and offers a five-minute extension at the time target.
The target never submits an answer automatically. `target_role` is an optional
label up to 120 characters. Optional `role_id` is a preset ID returned by
`/domains` and must match the selected domain. For technical interviews,
role scenarios replace the default technical/calibration prompts while retaining
the duration budget and other rounds. Explicit `focus_topic`, coding-only
practice, HR, and exact-question retries retain their original content.
Session and report responses include `role_id` and the canonical role label.
Exact-question retries stay at one question and focused spoken practice stays
at three questions. Timed sessions do not insert additional AI follow-ups.
The chosen duration is also returned in session summaries and reports.

The selected level sets prompt depth. New interviews rotate domain prompts and
algorithm exercises using the latest saved interview in the same domain and
track. The existing free-text `experience` field is still accepted as context.
React uses `response_mode: "voice"`. The default for older clients is `text`.
Opting into `coding_practice` starts an eligible technical session with two domain
exercises at intern/junior level or three at other levels. Each exercise has
`hands_on: true`, a `problem_id`, language starters, and public `samples`.
The remaining questions use the existing spoken answer contract.
Set `coding_only: true` to finish after the coding exercises. Alternatively, set
`focus_topic` to a key from `GET /api/interview/domains` → `practice_topics` to
request three curated spoken prompts. Opted-in technical practice can add one
AI follow-up. A provider failure keeps the curated plan.
`POST /api/interview/{id}/voice` upgrades owned active older sessions
idempotently, preserving saved answers and converting pending coding prompts.
An actual upgrade increments the session revision; concurrent changes are checked.
Unsupported domains or missing storage consent return 400. The session includes
`id`, `version`, `status`, `current_question`, `current_round`, `rounds`, `progress`,
saved `answers`, and creation/completion times. Question objects have `id`, `round`,
`type`, `prompt`, `difficulty`, and coding metadata where applicable.

Submit the IDs/revision from that response:

```json
{
  "session_id": "<session id>",
  "question_id": "screening-1",
  "version": 0,
  "request_id": "<unique UUID for this submission>",
  "answer": "I am preparing for a backend role...",
  "delivery": {"consent": true, "transcript": "I am preparing for a backend role...", "transcript_complete": true, "language": "en-IN"},
  "latency_ms": 42000,
  "skipped": false
}
```

Voice answers require a nonempty consented `delivery.transcript` matching `answer`;
written replacements and code are rejected with 422. An explicit skip needs no speech.
Answers allow 12,000 characters. Legacy text-mode coding accepts JavaScript/Python
code (50,000 characters) with an explanation, or an explicit skip. The request ID is retained for retries: reuse it after a lost response.
A stale revision/question returns 409 and the client reloads session state.
Concurrent requests may both call an external evaluator, but only one can advance
the stored revision. There is no paid/billing guarantee tied to evaluation count.

`GET /api/resume/analysis/role-fit` compares the authenticated user's latest
structured resume against published role rubrics. It returns counts and names of
demonstrated, limited, missing, and unreviewed required evidence. It also returns
the mapping from recognized skills to supported practice topics. The comparison
is based on resume evidence and creates no stored assessment. Individual role
and job-description reviews still use the existing match endpoints.

Reports expose `overall_score`, `score_label`, `score_note`, `round_scores`,
`qa_pairs`, `strengths`, `weaknesses`, `suggested_improvements`, and answer/skip
counts. The legacy `communication_score` field now displays as an answer structure indicator
(keyword/length cues); it does not verify relevance or spoken fluency. Correctness is distinct.
Skipped answers have null scores and are excluded from coaching summaries.
Behavioral questions never receive technical correctness, and technical difficulty
requires evaluated correctness. No evaluated correctness
means **null**, not zero or a passing grade. Reports can be requested while active.

## Optional delivery observations

`POST /api/interview/answer` requires `delivery` for spoken answers. Omit it for
hands-on code, legacy text answers, and skips. This object requires `consent: true`, an optional original recognized
`transcript` (≤12,000 characters), `transcript_complete` (boolean; false disables pace estimation), `language` (`en-IN`, `en-US`, `en-GB`), and optional:

- `audio`: `capture_ms`, `observed_ms`, `voiced_ms`, `speech_span_ms`, `pause_count`,
  `pause_ms`, `longest_pause_ms`, `sample_count`, `clipped_samples`.
- `camera`: `samples`, `face_samples`, `centered_samples`, `multiple_samples`.
- `focus`: `observed_ms`, `hidden_ms`, `hidden_count`.

Confidence self-ratings and client-calculated scores are not accepted. The server
computes `behavior` containing `fluency_score`, `confidence_cue`,
`attention_cue_percent`, evidence, eligibility and the heuristic version. See the
feature guide for exact thresholds/formulas and limits.

Durations are nonnegative integer milliseconds capped at one hour; counts are
bounded integers. Invalid duration/count relationships, unconsented data and
unknown observation fields return 422. Browser observations are not independently
verified. No audio/video upload endpoint is needed or enabled.

The server derives `evaluation.delivery` for non-skipped answers, including filler
counts, eligible words/minute, coverage, camera/tab percentages, automatic delivery cues,
coaching and measurement limits. Missing measurements remain null. The raw voice
transcript is used to derive delivery counts and is the stored voice answer. Legacy
text-mode submissions can still store an edited answer separately. `delivery_summary` aggregates eligible answer observations in
reports. Ownership, idempotent retries and deletion follow the existing session.
See [measurement definitions](VOICE_VIDEO_INTERVIEW.md).

## Code and speech

| Method / path | Request | Response / flow |
| --- | --- | --- |
| `GET /api/code/problems` | Bearer | Problem descriptions/starters; test cases omitted |
| `POST /api/code/run` | `{session_id,problem_id,language,code}` | Requires owned active matching coding question. For hands-on exercises, executes public samples only. |
| `GET /api/tts/voices` | Bearer | Supported voices and defaults |
| `POST /api/tts/synthesize` | `{text,voice?,rate?,pitch?}` | MP3 bytes, bounded to 6,000 text characters and 15s provider timeout |
| `GET /api/tts/speak` | Same fields as query parameters, Bearer | Compatibility MP3 response; prefer POST to keep text out of URLs |

Code results use `status: evaluated|unavailable|invalid`, `passed`, `total`,
`results`, and an optional message. Unconfigured/pending/unreachable provider
means unavailable. Compilation/runtime errors and invalid, non-finite, or excessively nested JSON output are failed
tests. Two Sum accepts indices in either order. No expected outputs are sent
to submitted programs; the API compares the returned values itself.

For a hands-on submission, send the session ID, question ID, revision, unique
request ID, `code` (up to 12,000 characters), and `language` (`javascript` or
`python`). Optional `coding_observation` contains `consent: true` and the same
`camera` and `focus` shapes described above. The API grades all cases and stores
aggregate sample and hidden counts without returning hidden inputs, expected
outputs, or per-case results. It stores coding observations separately from speech.
With `allow_ai` enabled, Groq may return `ai_review` alongside the test result.
AI review does not set correctness. An unavailable runner leaves correctness null.

Judge0 receives code with CPU/wall-time/memory/process/file limits and networking
disabled. It must be an independently secured service. The app never falls back
to Python `exec`, Node VM execution, or a local subprocess for submitted code.

## Errors and limits

Errors normally have `detail` as a string, validation array, or domain error
`{code,message}`. Client helpers normalize all three and retain HTTP status.
Common statuses: 400 invalid consent/settings, 401 authentication, 404 absent/foreign
resource, 409 state conflict, 413 request/file size, 415 unsupported document,
422 validation, 429 rate limit (`Retry-After`), 503 service unavailable.

Application rate limits are process-local: 30 credential/security attempts per IP
per minute, 120 other requests per signed access-token subject (or per IP when
unauthenticated), and an aggregate 600 authenticated requests per IP per minute. Production ingress must provide shared limits and trusted proxy
configuration. Responses are marked `no-store`. `/api/interview/v2`, `/api/video`,
old `/api/sessions`, `/api/answers`, marketplace/admin, and socket endpoints are
not mounted by FastAPI.

## Human-interview recruitment

All endpoints below are under `/api/recruitment` and require the existing Bearer
account. Organization roles are stored memberships checked on every operation;
signup cannot set privileges. Recruitment mutations require Atlas/replica-set
transactions. No personal practice history is included in recruitment responses.

| Method / path | Access / behavior |
| --- | --- |
| `GET /workspace` | Own organizations, pending verified-email invitations, own participant interviews, professional application and college participation |
| `GET /directory` | Bounded basic college directory; no student roster |
| `POST /organizations` | Create company/college with active owner membership |
| `GET /organizations/{id}` | Current member/admin; owner additionally sees team access |
| `PUT /organizations/{id}` | Owner/admin; organization fields plus current `version`; identity changes reset prior approval |
| `POST /organizations/{id}/team-invitations` | Owner/admin; `email`, `role: recruiter|viewer` |
| `DELETE /organizations/{id}/members/{user_id}` | Owner/admin; revoke member, owner cannot be removed |
| `GET /invitations/{id}` | Verified recipient only; pending, unexpired |
| `POST /invitations/{id}/accept` | Same recipient; `consent:true`, candidate `availability:[{start,end}]`, optional link `token`, college `share_with_employers` |
| `POST /invitations/{id}/decline` | Same verified recipient; ends pending invitation |
| `POST /invitations/{id}/renew` | Sender's authorized org staff; rotates hash and returns private link; owner required for team invites |
| `POST /invitations/{id}/send` | Same sender permissions; configured SMTP only, otherwise 503 with manual-delivery guidance |
| `GET /organizations/{id}/openings` | Current org member/admin, optional `offset` |
| `POST /organizations/{id}/openings` | Company owner/recruiter/admin; custom opening/rubric |
| `PUT /openings/{id}` | Same staff; opening fields plus `version`; applies to future invitations |
| `POST /openings/{id}/close` | Same staff; `version`; retains existing interviews |
| `POST /openings/{id}/candidates` | Same staff; `candidates:[{name,email,round_label}]`, 1–100; atomic import and duplicate rejection |
| `GET /organizations/{id}/bookings` | Org member/admin; scoped projections, optional `offset` |
| `GET /bookings/{id}` | Candidate, assigned interviewer, company member, consented referring college or admin |
| `PUT /bookings/{id}/availability` | Accepted candidate; `version,availability`; retain active appointment |
| `POST /professional` | Own application; experience, expertise, professional evidence/link and availability; status starts pending |
| `PUT /professional/availability` | Own application; retain active appointments |
| `GET /professionals?org_id=...` | Authorized company member/admin; approved professional pool without private verification evidence |
| `POST /professionals/{id}/verification` | Admin; `status:approved|rejected|suspended,note`; no self-approval |
| `POST /bookings/{id}/assignment` | Company staff/admin; `version,allocation_id,start,end,meeting_url`; the interviewer is resolved from an accepted work posting for this role. Checks remaining batch capacity, independence and both calendars. Arbitrary `interviewer_id` is rejected. |
| `POST /bookings/{id}/actions` | Scoped state machine; `version,action`, appropriate `note/conflict_clear/release_to_college` |
| `POST /bookings/{id}/evaluation` | Assigned approved interviewer; `version,ratings,strengths,improvements,recommendation,internal_notes`; both attendance confirmations required |
| `GET/POST /organizations/{id}/students` | College member reads; owner/recruiter/admin invites a student with `name,email` |
| `POST /students/{id}/screening` | College staff/admin; `version,outcome:pending|passed|not_selected,note` |
| `GET /organizations/{id}/partner-openings` | College member/admin; only openings authorizing this college |
| `POST /openings/{id}/referrals` | Authorized college staff/admin; `student_id,round_label`; passed screening and student employer-sharing consent required |
| `GET /organizations/{id}/placement-progress` | College member/admin; consented progress and separately authorized released feedback |
| `GET /admin` | Admin oversight of bounded organizations, professionals, interviews, cases and policies |
| `POST /organizations/{id}/verification` | Admin; reviewed status/note; suspension blocks normal org writes |
| `GET /organizations/{id}/audit` | Org member/admin; sensitive financial details projected by access |
| `GET /audit` | Admin, optional `offset`; append-only HTTP audit history |

Openings accept `title,domain,experience,skills,description,instructions`, optional
`partner_college_ids`, and 1–12 `criteria:[{id,label,max_score,guidance}]`.
Criterion scales are job-specific; there is no mandatory universal rubric.
Each invitation stores an immutable job/rubric snapshot.

Normal interview progression:
`invited → awaiting_assignment → offered → scheduled → in_progress → evaluated → reviewed`.
Offers can be declined/reassigned; active work can be cancelled, and a no-show
can be recorded after its end when attendance is missing. Actions include
`accept_offer`, `decline_offer`, `join`, `cancel`, `no_show`, `request_correction`,
`review`, `release_feedback`, `shortlist`, `hold`, `reject`, `hire`.
The company decision is distinct from the professional recommendation.
Participant scope takes precedence when an administrator is also the candidate
or interviewer. Participants cannot perform company approvals/review on their own
interview. Corrections reset the current decision to pending. Released decisions
are paired with their evaluation; later private decisions stay hidden until release.
Staff responses include `released_evaluation_revision`, `release_to_college` and
`feedback_up_to_date`.

Evaluation ratings require exactly one `{criterion_id,score,evidence}` per saved
criterion. `score:null` means not observed and still requires an explanation.
`recommendation` is `advance|hold|do_not_advance`. Original submissions and prior
released revisions survive corrections. Internal notes are not in candidate or
college projections. Meeting links are hidden until confirmed and never shown
to colleges. Attendance is explicitly self-attested.

### Financial test API

| Method / path | Access / behavior |
| --- | --- |
| `GET/POST /pricing` | Admin; create explicit immutable test-policy versions; no seeded prices or commissions |
| `POST /bookings/{id}/quote` | Admin; `version,policy_id`; snapshot policy, billing and amounts for offered work without collected funds |
| `POST /bookings/{id}/quote/approve` | Company owner/admin; current `version`; commercial approval |
| `POST /bookings/{id}/finance-events` | Admin; `mode:test,idempotency_key,action,note`, optional refund `amount_minor`; action `collect|collection_failed|refund|payout|payout_failed` |
| `GET /bookings/{id}/statement` | Company owner/recruiter, assigned interviewer or admin; projected test statement, never a valid tax invoice |
| `POST /cases` | Actual company/candidate/interviewer parties/admin; `booking_id,kind:complaint|dispute|refund_request,message` |
| `GET /cases` | Own filed cases; admins see all |
| `POST /cases/{id}/resolve` | Admin; `version,status:resolved|dismissed,note` |

Amounts are integer minor units, initially INR/paise. Policy fields include
`base_fee_minor`, fixed/basis-point company fee and commission values, explicit
optional tax/withholding rates and tax basis, supplier/tax metadata and notes.
Percentage values use basis points; values above 10000 are rejected. Currency
and precision are retained per quote. Float amounts and live mode are rejected.
See OpenAPI for the exact bounded schemas.

Finance history is append-only through the API. Repeated matching idempotency
keys return the original event; changed payloads under the same key return 409.
Duplicate collection, over-refund, double settlement and open-dispute settlement
are rejected transactionally. Cancelling does not automatically refund. All
movements are simulated; there is no payment-provider integration or live action.
See [operations and business decisions](RECRUITMENT_OPERATIONS.md).

### Recruitment lists, scheduling, updates and quality

All paths below use `/api/recruitment`; authentication and current role access
apply to every result. Candidate projections contain only explicitly released
feedback and decisions; list searches cannot probe intentionally hidden emails.

| Method / path | Access / behavior |
| --- | --- |
| `GET /my-bookings` | Own `role:candidate|interviewer`, `status`, literal `q`, `sort:upcoming|newest`, `offset`, `limit`; returns items/total/has_more |
| `GET /organizations/{id}/bookings` | Company-scoped database filtering and paging with the same search/sort parameters |
| `GET /organizations/{id}/openings` | Title/status search and paging |
| `GET/POST /organizations/{id}/templates` | Company members read; owner/recruiter/admin write; reusable editable opening requirements/rubric only |
| `DELETE /organizations/{id}/templates/{template_id}` | Authorized company staff; removing a template does not change existing openings/bookings |
| `GET /bookings/{id}/slots` | Non-participant company staff; `interviewer_id,duration_minutes`; approved matching independent expert, shared free slots in next 30 days; advisory only |
| `GET /bookings/{id}/calendar` | Confirmed participant/company; authenticated `{filename,content}` UTC calendar file; cancelled confirmed appointment exports cancellation |
| `GET /notifications` | Own paged updates; rechecks current booking/membership/sharing access |
| `POST /notifications/{id}/read` | Actual recipient with current access; idempotent read marker |
| `GET/PUT /notification-settings` | Own email opt-in; enabling requires verified email; GET reports SMTP availability |
| `GET/POST /bookings/{id}/quality-review` | Company/assigned expert can read; non-participant company staff can submit evidence-backed quality only after evaluation review |
| `GET /professional/quality` | Own aggregated company quality reviews, latest per interview |
| `GET /quality` | Admin-only paged quality oversight; no automatic ranking or candidate scoring |

Quality POST requires current booking `version`, `evaluation_revision`, integer
`evidence_quality,job_relevance,professionalism` ratings 1–5, and supporting `note`.
One immutable review is accepted per evaluation revision; concurrent corrections
and duplicate reviews return 409. Candidates and colleges cannot read these reviews.
Notification emails are optional, leased/retryable SMTP outbox delivery; email
failure does not remove in-app updates. No real money moves.

### Coding runner availability

`GET /api/code/runner` requires authentication and reports safe configuration
status only, without provider URL, credentials or a speculative health claim.
`POST /api/code/run` still requires the user's own active coding question and
uses server-selected sample inputs. Queued provider jobs are polled within bounded
connection budgets; unavailable infrastructure never produces a correctness score.
See [runner setup and real verification](../deploy/JUDGE0.md).

### Connected recruitment workflow

All paths below start with `/api/recruitment`. Organization and participant
authorization is checked on the server; choosing a signup purpose grants no
privileges. List responses use bounded offset/limit pagination and total counts.

| Endpoint | Purpose and boundary |
| --- | --- |
| `POST /organizations/{id}/approval-request` | Owner submits `{version,message}` for manual platform approval. |
| `GET /organization-reviews` | Admin searches/filter/pages company and college approval records. |
| `POST /organizations/{id}/verification` | Admin records `{version,status,note}`; cannot approve their own organization. |
| `GET /partners/directory?org_id=...` | Scoped directory of opposite-kind approved organizations and connection status; no billing/member/student data. |
| `GET/POST /organizations/{id}/partnerships` | Authorized organization requests a company–college connection. |
| `POST /partnerships/{id}/actions` | Versioned counterpart acceptance/decline or end. Admin may end but cannot accept for a party. |
| `GET /organizations/{id}/partner-opportunities` | College discovers open roles of its active company partners. |
| `GET/POST /organizations/{id}/collaborations` | Either partner requests interviews for a specific company opening. |
| `POST /collaborations/{id}/actions` | Counterpart agrees before referral access; ending stops future access. |
| `GET /partnerships/admin` | Admin oversight with ending controls, no unilateral partner acceptance. |
| `GET /organizations/{id}/student-status` | College-only paginated roster, consent/screening, truthful cohort counts and scoped latest interview status. |
| `GET /organizations/{id}/placement-progress?student_id=...` | Search/page the student's full consented college interview history; foreign-college IDs rejected. |
| `GET/POST /organizations/{id}/interviewer-opportunities` | Approved company posts and manages interviewer work. |
| `POST /interviewer-opportunities/{id}/status` | Authorized company opens/closes a versioned request. |
| `GET /interviewer-opportunities` | Approved professionals browse eligible public work listings. |
| `GET/POST /interviewer-opportunities/{id}/applications` | Company reviews its applicants; verified experts apply with sharing/conflict consent. |
| `GET /interviewer-applications/mine` | Private professional application history, retained when new applications are unavailable. |
| `POST /interviewer-applications/{id}/actions` | Company owner `accept` allocates the complete posting to one applicant; company staff can decline, applicants can withdraw before acceptance. Version, independence and current terms are checked. Legacy shortlists do not authorize bookings. |
| `GET /work-allocations` | Company staff use `org_id` and optional `opening_id`; without `org_id`, interviewers see their own awards. Paged, with remaining capacity and immutable compensation/rubric snapshots. |
| `GET /quote-queue` | Admin finds offered assignments still awaiting a test quotation. |
| `GET /learner-overview` | Same learner account sees private practice entry points and its own recruitment invitations/interviews. |

Opening creation cannot set partner colleges unilaterally; edits preserve the
agreed partner set. New referrals require current approval, an active bilateral
connection, an active opening collaboration and the student's sharing consent.
Postings require `opening_id`, `planned_interviews` and positive integer
`fee_per_interview_minor` (paise). The server copies the role's criteria/instructions
and computes `total_fee_minor`. Applications require `accept_terms: true` and
`opportunity_version`; an owner acceptance awards the whole batch exactly once.
Bookings require its `allocation_id`, reserve capacity transactionally and use
the awarded scorecard and rate. Rescheduling the same booking does not consume
another place. Cancellation before attendance frees its reservation. Appointment
confirmation still checks independence, email verification and both calendars.
Pricing policies add configured charges/deductions without overriding awarded pay.
Company quotes expose bundled service/tax/total; interviewer
quotes expose agreed compensation/deductions/net; full margins remain admin-only.

### Release workflow and account controls

- `GET /api/ready` is public, bounded transaction readiness: 200 or 503. Production
  readiness also requires valid admin MFA configuration. `/api/health` is liveness.
- `GET /api/operations/status` is admin-only and reports provider configuration,
  database readiness, notification failures, recorded backups and process counters.
- `GET /api/auth/security` reports the account's factor state without secrets.
  `POST /api/auth/security/enroll` accepts a current password or restricted enrollment
  challenge and returns the setup key. `/confirm` verifies a TOTP and returns once-only
  recovery codes and a new access token. `/verify` consumes a restricted login challenge
  and an authenticator/recovery code. `/disable` and `/recovery-codes` require password
  reauthentication and a valid factor; admin enforcement is rechecked transactionally.
  Password reset retains MFA. Challenge JWTs cannot authorize normal API routes.
- `POST /api/recruitment/organizations/{id}/students/import-preview` accepts `{csv}`
  with name,email headers. The response contains every row/error and a checksum.
  `/students/import` additionally requires `checksum` and a client `request_id`;
  the confirmed batch is atomic and retry-safe, and sends no email automatically.
- `PUT /api/recruitment/students/{id}/consent` is learner-owned and versioned:
  action `update_sharing` saves `share_with_employers`; `withdraw` requires
  `confirmed:true`, stops referrals and revokes college interview access.
- `GET/POST /api/recruitment/organizations/{id}/ownership-transfer` reads or requests
  a verified-teammate handover. POST requires the actual owner's current password.
  `/ownership-transfer/respond` takes version/action and the recipient password for
  acceptance. Only the named people can respond; acceptance is transactional.
- `GET /api/recruitment/action-summary` returns scoped pending actions and safe links.
- `GET /api/recruitment/admin/bookings` gives administrators a searchable, status-filtered, paginated interview list; supports `q`, `status`, `sort`, `offset` and `limit`. Non-admin accounts are denied.
  Workflow notifications recheck membership and sharing before reading or delivery.
  Admin-only `GET/PUT /api/recruitment/workflow-policy` controls response targets
  and reminders. Overdue targets never imply consent or make decisions automatically.
- A deletion request supports `GET /api/policies/requests/{id}/deletion-plan`,
  user-owned `POST /confirm-deletion` (password + `DELETE MY ACCOUNT`), and
  `POST /cancel-deletion`. Admin-only `PUT /retention-hold` records a reason;
  `POST /execute-deletion` requires the current plan hash, user confirmation and
  narrative/retention review. Execution erases private preparation/credentials,
  redacts direct contact fields and records required retained facts and erasure
  tombstones. Normal status updates cannot complete confirmed account deletion.

See [operator and restore instructions](RELEASE_OPERATIONS.md) for keys, configuration,
backup size limits, current erasure journals and the isolated restore safeguards.
