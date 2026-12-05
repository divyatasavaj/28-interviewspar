# InterviewSpar repair checklist — branch b3

## Clear role registration — 5 December 2026

- [x] Add visible Student/Candidate, Company, College and Interviewer registration choices.
- [x] Explain role-specific setup and retain the selected role without granting privileges.
- [x] Verify setup, returning sign-in, mobile layouts and publish the changes to Vercel.

Verified: 393 backend tests, 126 frontend tests, 35 isolated registration/interview
acceptance checks, production build and lint. Live role links, keyboard selection,
mobile layouts and signup policy loading pass. Signup intent grants no privileges;
organization applications enter platform review with duplicate protection.

## Vercel hosting — 5 December 2026

- [x] Configure one Vercel project for the frontend and FastAPI with shared `/api` routing.
- [x] Keep deployment secrets, demo databases and local dependencies out of uploads.
- [x] Align resume upload limits with Vercel and provide authenticated scheduled maintenance.
- [x] Verify the production frontend build, 380 backend tests and 120 frontend tests.
- [x] Publish to the owner's Vercel account and verify the live website and API.

Published at https://introspace-eta.vercel.app. The public homepage, deep links,
API health/readiness and protected endpoints pass. Email delivery, an online code
runner and a reminder scheduler still need operator configuration. Follow the
[Vercel guide](docs/VERCEL.md) for private settings and checks.

## Posted interviewer work and company scorecards — 4 December 2026

- [x] Company publishes interview count, offered compensation and full evaluation scorecard.
- [x] Verified interviewers review the terms and apply with explicit consent.
- [x] Company owner accepts one application and allocates the entire batch atomically.
- [x] Schedule only against accepted work; remove arbitrary interviewer selection.
- [x] Preserve the agreed rubric and rate; enforce capacity and safe rescheduling.
- [x] Keep candidate and college records free of private batch financial terms.
- [x] Update sample data and connected client flowcharts without resetting existing work.

Verified: 367 backend tests, 116 frontend tests, 16 live allocation checks,
35 recruitment checks, 18 partner checks and 36 sample-data checks. All 14
browser journeys passed across the main run and focused recheck of two Chrome
interruptions. Build and lint pass with existing warnings.

## Connected client flow — 4 December 2026

- [x] Remove the demo account-switch bar; retain normal sign-in and isolated sample sessions.
- [x] Simplify company, college, interviewer and admin navigation around their main tasks.
- [x] Explain the next responsible person at invitation, booking, quotation, attendance and feedback steps.
- [x] Preserve search, status, page and workflow location when opening and closing interviews.
- [x] Add a protected, searchable and paginated admin interview list.
- [x] Replace confusing sample labels with named fictional people, organizations and uploadable resumes.
- [x] Provide a compact client workspace without deleting existing demo history.
- [x] Document the connected roles and exceptions in the [client flowcharts](docs/CLIENT_FLOW.md).
- [x] Verify six logins, connected role navigation, privacy restrictions and complete recruitment handoffs.

Current checks: 357 backend tests, 115 frontend tests, 12 Chrome journeys,
35 recruitment, 16 listing and 34 sample-data integration checks passed.
Production build and lint pass with existing warnings. Transactions remain test-only.
Use the [simple logins and walkthrough](docs/DEMO_DATA.md) for client review.

## Expressive light UI — 4 December 2026

- [x] Give coding, technical and HR practice distinct coral, blue and lilac accents on light neutral surfaces.
- [x] Add editorial Manrope/DM Serif Display headings, Inter body text, dimensional controls and responsive bento cards.
- [x] Verify desktop/mobile layouts, keyboard focus, text contrast and reduced motion.
- [x] Recheck all six roles and prepare the verified changes for b3.

## Completed release requirements

- [x] Workflow alerts, pending-action counts and safe notification links.
- [x] College CSV preview, duplicate/error reporting and confirmed bulk invitations.
- [x] Learner employer-sharing controls and placement withdrawal.
- [x] Fresh-PC preflight and authenticated service readiness.
- [x] Replica-set journeys and six-role browser smoke checks in CI.
- [x] Waiting/overdue guidance with configurable reminder and request policies.
- [x] Verified, recipient-accepted organization ownership handover.
- [x] Admin two-step authentication with enrollment and recovery controls.
- [x] Encrypted backups and a tested, isolated restore workflow.
- [x] Operational monitoring and useful liveness/readiness checks.
- [x] Confirmed account deletion with explicit retention/hold handling.

353 backend tests, 112 frontend tests, 3 ML tests, 19 release acceptance groups,
and 10 browser journeys pass. The other recruitment runners passed 35, 13, 18
and 34 groups respectively. Build and lint pass with retained legacy warnings.
See [verification](docs/RECRUITMENT_VERIFICATION.md) and
[setup and operator guide](docs/RELEASE_OPERATIONS.md). External production keys,
SMTP, backup storage and operator policies still require deployment configuration;
real payments remain disabled.

## Targeted interview and resume practice

- [x] T47: Streamline dashboard, coding workspace, and feedback reports.
- [x] T48: Add coding-only sessions, device checks, and draft recovery.
- [x] T49: Select skill-focused questions from practice history and generate bounded AI follow-ups.
- [x] T50: Compare role evidence and link resume gaps to focused practice.
- [x] T51: Verify and publish the complete flow on b3.

220 automated tests, 37 live API checks, and 172 Chrome checks passed. See
[the verification report](docs/SITE_TEST_REPORT.md).

## Hands-on coding rounds

- [x] T44: Add domain exercises, sample runs, isolated hidden grading, and optional AI code review.
- [x] T45: Add the in-call editor, camera and tab observations, and saved coding feedback.
- [x] T46: Verify the coding and speech journeys, then publish to b3.

Live provider setup: configure `JUDGE0_API_URL` for execution. The local Judge0
endpoint is unset. The app uses `openai/gpt-oss-20b` as its default Groq model.
The editor and report show when provider results are unavailable.

## Interview practice improvements

- [x] T39: Clarify playback, microphone recovery, transcript review, and submission in the call.
- [x] T40: Surface answer-specific feedback and make review and print layouts more compact.
- [x] T41: Select prompt depth by experience and rotate domain questions and algorithm exercises.
- [x] T42: Surface interview actions on the dashboard and link resume matching to its dedicated page.
- [x] T43a: Verify the full journey with automated tests, live MongoDB, desktop/mobile Chrome, and PDF text extraction.
- [x] T43b: Publish the checked changes on b3.

Verification passed for 212 automated tests, 37 live API checks, and 144 Chrome
checks. Build and lint passed with existing warnings. See [the site test
report](docs/SITE_TEST_REPORT.md).

## Page organization and navigation

- [x] T36: Standardize navigation, page widths, headings, cards, forms, and action hierarchy across public and workspace pages.
- [x] T37: Reorganize dashboard, account sections, resume results, report metrics, and call controls while preserving all existing features.
- [x] T38: Verify desktop/mobile journeys and print evidence, publish, and leave the user's localhost app running.

Organization verification: 48 frontend tests, 126 complete-site browser checks,
44 focused workspace/call/print checks, and 2 final setup layout checks passed.
Report PDF evidence was extracted and verified. Build and lint passed with existing
warnings. See [the site test report](docs/SITE_TEST_REPORT.md).

## Full-screen speech-only call

- [x] T33: Replace round steps and answer/code editors with a full-screen call and read-only spoken captions; support re-recording and voice-only API enforcement.
- [x] T34: Replace confidence self-rating with automatic delivery/attention cues, evidence, thresholds, missing-data handling, and saved report integration.
- [x] T35: Complete all regression/browser journeys, review desktop/mobile, document and publish on b3.

Speech-only verification: 160 backend tests, 48 frontend tests, 122 full-site Chrome
checks and 29 final focused call checks passed. Build and lint passed with retained
legacy warnings. Automatic behavior cues are documented practice heuristics;
independent accuracy validation remains outstanding.

## Core voice/video interview integration

- [x] T30: Connect the call UI, local avatar/camera, automatic spoken questions, and microphone answers to the canonical saved interview.
- [x] T31: Persist validated delivery observations and display fluency/filler, camera/page-focus, and self-rated confidence feedback with explicit limits.
- [x] T32: Verify media cancellation, transcript finalization, permissions, persistence, and full browser journeys; document and publish on b3.

Voice/video verification: 153 backend tests, 47 frontend tests, 114 full-site Chrome
checks, and 24 final focused call checks passed. Build and lint passed (19 retained
legacy warnings; lazy face-model bundle-size warning). Browser media is synthetic;
real-device speech accuracy remains a separate acceptance task. See
[the feature guide](docs/VOICE_VIDEO_INTERVIEW.md) and [verification record](docs/SITE_TEST_REPORT.md).

## Sky blue and beige UI refresh

- [x] T27: Apply the approved sky blue, beige, and navy design to the original React pages; refine headings, navigation, interview setup, room, reports, and account screens.
- [x] T28: Add subtle entrance/hover motion, visible keyboard focus, and reduced-motion support; verify phone and desktop layouts.
- [x] T29a: Run frontend tests, lint, production build, and isolated Chrome journeys; document results.
- [x] T29b: Publish the verified UI refresh on b3 (`81cb677`, pushed and fetched back for verification).

UI refresh verification: 36 frontend tests, 98 complete-journey Chrome checks, and
49 final visual/accessibility checks passed. Build and lint passed (24 existing
warnings). The interrupted run’s homepage overflow and stale coding-prompt defects
are fixed. See [the current verification record](docs/SITE_TEST_REPORT.md).

The supported application is React → FastAPI `/api` → MongoDB. Existing local
work and upstream b3 resume-intelligence changes were preserved. Checked tasks
below describe source repairs and local verification; they do not claim production
acceptance or completion of every aspirational feature in the historical PRD.

## Completed repair tasks

- [x] T01: Protect runtime data/secrets, preserve the local baseline, integrate upstream b3, and document the current architecture.
- [x] T02: Repair auth/profile/password contracts, token revocation, ownership checks, request limits, and disable unowned socket access.
- [x] T03: Connect one persistent interview contract across screening, calibration, HR, technical/coding, behavioral, and reflection rounds.
- [x] T04: Add consent, owned session/resume storage, compact history, deletion, and reports from recorded evidence.
- [x] T05: Preserve/test PDF/DOCX evidence extraction, reject malformed/scanned documents, and remove fabricated fallback facts.
- [x] T06: Replace host execution with an isolated Judge0 adapter; distinguish failed code from unavailable execution and test output comparison.
- [x] T07: Connect frontend account/interview/code/report navigation; show service errors, normalize auth/assessment responses, and remove false-success placeholders.
- [x] T08: Repair ML feature parity, latency/score units, zero handling, train/validation/test separation, and provenance; document synthetic-data limitations.
- [x] T09: Retire conflicting FastAPI/v2 routes from the supported app; fix reviewed legacy validation/state bugs and unsafe execution paths.
- [x] T10: Tighten legacy marketplace/privacy boundaries, correct product claims, and restrict certificate minting to the issuer on test networks.
- [x] T11: Run meaningful backend, ML, frontend, syntax, configuration, and diff checks; add regressions for observed integration failures.
- [x] T12a: Update setup/API/deployment/source-map documentation and add CI/deployment examples.
- [x] T12b: Complete staged sensitive-data review, commit remaining task groups, push b3 without force, and verify the remote commit.

## Verification record — 2026-11-03

| Check | Actual result |
| --- | --- |
| Backend unittest suite | 136 passed; includes resume parser/assessment and synthetic HTTP ownership, complete rounds, retry/stale state, consent/deletion, auth revocation, compact history, code-provider, and chunked-upload cases |
| ML unittest suite | 3 passed; JS/Python feature parity, synthetic consistency, zero handling and unsupported label fallback |
| Frontend tests | 11 passed; resume score/validation semantics and actual API-client contracts |
| Frontend production build | Passed |
| Frontend Oxlint | Exit 0; 24 warnings remain in retained legacy components/context and one existing test parameter |
| Python source syntax | 90 files passed |
| Node source syntax | 29 files passed, including Hardhat configuration/deploy script |
| Ruff selected repaired Python modules | Passed (`F` correctness rules); not a whole-repository formatting claim |
| CI YAML / selected JSON configuration | Parsed successfully |
| Diff whitespace / merge markers | Passed; no conflict markers |

User-approved missing PDF dependencies were installed only into the ignored
project `.venv`; global dependencies were not changed. Backend HTTP tests use
synthetic in-memory collections and provider mocks, not personal/live databases.
A dependency deprecation warning remains for the inherited Starlette/httpx test
integration; tests pass. The virtual environment inherits existing system packages,
so a clean CI install remains useful independent validation.

ML metadata records 211 examples (210 synthetic, 1 labeled seed), ~97.6% validation
accuracy, and 100% on a 43-example synthetic-heavy test partition. This is not
candidate-performance evidence; `production_validated` remains false. Generated
classifier pickles, personal JSON data, secrets, logs, dependencies, and build
outputs are excluded from commits.

## Outstanding acceptance and feature work

- [x] Run real MongoDB integration/concurrency tests in a disposable database: indexes, restart persistence, ownership, answer races, and deletion. See the site test report.
- [ ] Validate MongoDB backup/retention and disaster recovery independently.
- [x] Run Chrome desktop/mobile acceptance: registration, account/profile, PDF resume and matching, complete HR/technical rounds, saved reports/PDF generation, skip/early finish, deletion and credential changes. All 96 recorded checks passed.
- [ ] Verify physical-device speech, native print dialogs, screen readers, Safari and Firefox. Chrome emulation does not establish these behaviors.
- [ ] Restore successful Groq/Edge TTS integration and configure/validate Judge0. Synthetic diagnostics returned Groq HTTP 404 and Edge TTS HTTP 403; coding remains explicitly unavailable without Judge0.
- [ ] Run the new GitHub CI workflow and build/deploy the Docker/nginx examples in a test environment. Examples were not deployed locally.
- [ ] Compile/test the Solidity contract and validate issuer authorization on a local chain before any Sepolia deployment. Only JS syntax was checked; no wallet transaction occurred.
- [ ] Gather consented independent candidate data, review annotations, and validate/calibrate ML signals. Current bootstrap data cannot support hiring decisions.
- [ ] Acquire permitted market evidence and manually review role rubric weights before claiming validated role scores. Current seed aggregate scores remain unavailable.
- [ ] Expand the curated question bank and validate correctness rubrics against independently scored answers.
- [x] Implement account erasure, password reset/email verification and MFA. Erasure exposes retention holds and requires documented review; production retention periods remain operator-defined.
- [ ] Decide whether to remove or rebuild the retained legacy UI/API modules. Live rooms, production billing, marketplace booking, automated anti-cheat, and certificate issuance remain outside the supported app.
- [ ] Add OCR only with an explicit implementation/validation plan; scanned resumes are currently rejected with guidance.

## Task commits

- `97e39a5`: preserve local work and initial repair checklist.
- `46b4675`: merge upstream b3 resume-intelligence/page updates.
- `b5e98a9`: ML features, validation split, and provenance repairs.
- `24bba38`: canonical authentication, resume, interview, safe execution, UI integration, and regression tests.
- `c392854`: legacy isolation, privacy/authorization fixes, issuer restriction, and corrected product claims.
- `055b26e`: current architecture/API/setup documentation, CI, deployment examples, and verification checklist.
- `10c25a6`: normalize whitespace preserved from the original local work and CSV line endings.

The repair commits were pushed to `origin/b3` without force and fetched back at
`10c25a6` to confirm publication. The final checklist confirmation follows that
commit. No personal/runtime data or private environment values were found in
the outgoing changes. GitHub Actions execution is not yet verified; the workflow
is committed for subsequent remote validation.

## Follow-up quality review

- [x] T13: Reject non-finite/deep code output and malformed provider responses.
- [x] T14: Prevent password-change writes after concurrent credential revocation.
- [x] T15: Separate behavioral/technical evaluation and stop technical adaptation from unverified text cues.
- [x] T16: Omit skipped answers from evaluation and report weaknesses.
- [x] T17: Repair the HR start link, voice preferences, duplicate fallback, and late dictation callbacks.
- [x] T18: Reject malformed API/auth responses and protect fresh tokens from stale 401 responses.
- [x] T19: Correct unsupported product claims, track counts, sampled-score labels, and JD unavailability wording.
- [x] T20: Run the full follow-up checks: 142 backend, 3 ML, and 17 frontend tests passed; build passed; lint retains 24 legacy warnings.

See [quality review](docs/QUALITY_REVIEW.md) for confirmed findings, fixes,
regression evidence, and remaining limitations. The earlier verification table
is retained as the initial repair record.

## Site testing follow-up

- [x] T21: Add opt-in live HTTP/MongoDB journeys with synthetic data and verified cleanup.
- [x] T22: Add component rendering coverage for every routed page and repair authentication field labels.
- [x] T23: Repair clipped tablet navigation and remove unsupported home-page ratings/live metrics and the misdirected demo CTA.
- [x] T24: Keep routine profile reads out of the credential-attempt limit; verify the stricter credential limit remains enforced.
- [x] T25: Correct password-length instructions and associate account/resume labels with their controls.
- [x] T26: Finish Chrome acceptance and record the 96 passing checks, provider failures, and remaining manual verification.

Commands, coverage, evidence and service limitations are recorded in
[the site test report](docs/SITE_TEST_REPORT.md).

## Practice experience improvements

- [x] Upgrade the coding editor and compiler feedback.
- [x] Add dashboard progress and a recommended next session.
- [x] Summarize report strengths and areas to improve.
- [x] Save questions and retry a selected question.
- [x] Save progress on resume preparation checklists.
- [x] Create a preparation plan from role and interview date.
- [x] Refine typography, loading/retry states, and mobile controls.
- [x] Verify the complete flow and commit to b3.

Verified with 178 backend tests, 49 frontend tests, 148 standard browser checks, and 39 preparation/coding browser checks. Production build passed. Coding tests used a simulated runner and synthetic camera input. Dependency audit reported zero vulnerabilities.

## Job-description preparation

- [x] Match pasted requirements to supported topics and curated questions.
- [x] Generate an editable schedule with selectable topics and focused practice links.
- [x] Save the plan to the signed-in account without storing the pasted description.
- [x] Verify generation, editing, persistence, validation, and practice navigation.

## Feedback, accounts, and repeat practice

- [x] Add worked coding approaches and spoken answer guidance after submission.
- [x] Add password reset and email verification.
- [x] Mark insufficient scoring evidence and add a reproducible quality benchmark.
- [x] Show comparable results by skill with practice links.
- [x] Add opt-in email reminders with local days and times.
- [x] Save question, test case, and feedback flags from reports.
- [x] Verify 182 backend tests, 50 frontend tests, production build, and 56 targeted Chrome checks.
- [x] Verify recovery, reminders, reports, and skill comparisons on disposable MongoDB with captured mail.
- [x] Run the feedback benchmark on eight trusted Python submissions and four spoken fixtures, including live AI grading.
- [ ] Verify production email delivery and hosted Judge0 grading once service settings are available.

## Coding interview recovery

- [x] Add a dedicated coding track entry and retain it through sign-in.
- [x] Resolve alternate coding links and select an available coding domain.
- [x] Retry opening an interview after a failed request.
- [x] Keep writing/submission available when the advanced editor download fails.
- [x] Verify 31 targeted Chrome checks, including blocked session/editor requests, camera, drafts, submission, feedback, and retry.
- [x] Verify 50 frontend tests, production build, and lint (existing legacy warnings remain).

The original 42-check coding/combined journey also passed locally. Browser grading used a synthetic runner. Hosted code execution still requires Judge0 configuration.

## Interview usability and length review

- [x] Route generic start actions through the Technical, Coding, and HR chooser.
- [x] Offer 10, 15 (default), and 30-minute targets with shorter question sets.
- [x] Keep a paused/resumable countdown visible and offer a five-minute extension.
- [x] Keep End interview visible while scrolling and explain the finish flow.
- [x] Let students save a current spoken answer or code solution before finishing.
- [x] Pause the turn while confirming finish and recover a failed completion without resubmitting the saved answer.
- [x] Add 11 role presets backed by existing domains/topics and save new-role requests.
- [x] Refine setup cards, mobile layout, browser guidance, and student instructions.
- [x] Verify 188 backend tests, 53 frontend tests, production build, and lint.
- [x] Verify 155 standard, 45 coding/combined, and 17 focused recovery Chrome checks, plus 37 live HTTP/MongoDB checks.

Browser tests used synthetic speech/camera and coding-runner responses. Hosted Judge0 remains unconfigured in this environment. Role presets reuse existing question coverage; requests for deeper role-specific banks are stored in role_requests for review.

## Guided demo and interview recovery

- [x] Add a public guided question → transcript review → feedback walkthrough at /demo.
- [x] Support an example path without devices and a personal spoken-answer path.
- [x] Preview the camera and record/replay an optional local silent clip for up to two minutes.
- [x] Release media, revoke clip URLs, and preserve the finalized answer when feedback must be retried.
- [x] Recover recognized spoken drafts per session/question after refresh, without restarting microphone capture.
- [x] Mark recovered transcripts incomplete and leave prior audio/camera measurements unavailable.
- [x] Clear drafts on confirmed submission, completion, deletion, and logout.
- [x] Add 55 curated role scenarios across the 11 existing role presets.
- [x] Improve demo entry links, mobile navigation, setup context, and report role labels.
- [x] Verify 196 backend tests, 60 frontend tests, production build, and lint with existing legacy warnings.
- [x] Verify 164 standard, 31 coding, and 23 demo/recovery Chrome checks.

The camera recording was exercised with native MediaRecorder and synthetic camera footage.
Speech recognition was simulated in browser checks. Hosted Judge0 and real-device media quality
remain deployment checks. Demo feedback is stateless and uses no external AI request.

## Recruitment expansion

- [x] Inspect current runtime and legacy simulations; confirm meeting links and India/INR test finance.
- [x] Write repository-grounded scope, workflows, permission matrix, data model and phased plan.
- [x] Implement organization, candidate, college, and professional onboarding workflows.
- [x] Implement conflict-safe assignments, human evaluations, decisions, release and audit.
- [x] Implement versioned pricing, test collection/refund/payout ledger and disputes.
- [x] Build connected light recruitment UI and operator documentation.
- [x] Verify participant journeys, isolation, concurrent operations and existing preparation.
- [x] Commit and push completed phases to b3.

Verified: 206 backend tests, 68 frontend checks, 27 real transaction journey checks,
17 existing student-flow Chrome checks, operator bootstrap/revocation, standalone
database recovery, and managed-browser recruitment/college/team/test-finance flows.
Standalone recruitment Chrome automation stalled locally; its full pass is not
claimed. See [the verification record](docs/RECRUITMENT_VERIFICATION.md).
Live finance remains disabled. Production business, tax, provider and retention
decisions remain explicit launch gates.

## Recruitment flow corrections

- [x] Open the relevant workspace and route accepted invitations to the next step.
- [x] Focus details, refresh on return, and provide sign-in recovery.
- [x] Preserve drafts and avoid duplicate attendance confirmation.
- [x] Explain empty interviewer, pricing and college-partner lists.
- [x] Correct admin/participant overlap and prevent self-review/approval.
- [x] Pair released feedback with outcomes; retain sharing choices.
- [x] Verify 210 backend tests, 78 frontend checks, 29 database checks, build/lint and targeted browser flows.
- [x] Prepare the verified follow-up corrections for b3.

## Faster recruitment, easier booking and policies

- [x] Load screens on demand with accessible loading and recovery.
- [x] Search/filter/page candidate, interviewer and company interview lists.
- [x] Suggest shared free slots and export scoped calendar appointments.
- [x] Deliver private in-app updates and optional SMTP email updates.
- [x] Publish accurate pilot Terms/Privacy with versioned signup acceptance.
- [x] Save reusable company role and evaluation templates.
- [x] Record evidence-based private interviewer quality reviews.
- [x] Verify participant boundaries and complete flows: 251 backend tests, 86 frontend tests, 35 recruitment and 13 listing/template database groups; production build and lint passed (existing legacy warnings only).
- [x] Commit the verified recruitment release for b3.

## Sample execution follow-up

- [x] Identify missing runner configuration and synchronous-only provider limitation.
- [x] Support bounded queued submissions and configurable provider authentication.
- [x] Show runner availability and useful setup/retry guidance in the editor/report.
- [x] Decode real Judge0 wrapped Base64 without weakening strict validation.
- [x] Enforce response/parse deadlines and configurable bounded provider waits.
- [x] Restore the dedicated private runner, preserve cached images, rotate credentials and keep execution networking disabled.
- [x] Verify the exact screenshot exercise: JavaScript and Python 2/2 public samples; wrong answer detection; hidden grading and saved report.
- [x] Verify the browser cycle: Run samples 2/2 → Submit → report with 2/2 sample and 3/3 hidden results.
- [x] Pass 272 backend and 86 frontend checks; production build/lint; keep credentials outside Git.

## Persistent module demo data

- [x] Seed nine fictional role accounts in a reserved, separate database.
- [x] Add practice reports, a resumable coding session, resume/JD examples, preparation progress and bookmarks.
- [x] Add company/college/interviewer/candidate scenarios, templates, test earnings, disputes, updates, quality and privacy requests.
- [x] Provide uploadable resume, job-description text, CSV and single-use demo account links.
- [x] Add a one-command launcher, one-click role switching, preserved edits and explicit reset.
- [x] Preserve reset indexes, revoke old demo sessions on reset, and exclude demo controls from normal production builds.
- [x] Verify 284 backend tests, 86 frontend tests and 31 real demo flow checks; build/lint and browser checks passed.
- [x] Fix missing quotation-approval updates discovered while preparing demo scenarios.
- [x] Confirm launcher restart preserves accounts, practice history and login.

## Simpler pages by role

- [x] Derive navigation from current memberships, assignments and invitations.
- [x] Open the relevant workspace after login and preserve invitation/report links.
- [x] Show each role its relevant menu; retain optional personal practice for everyone.
- [x] Remove duplicate interview selection, stale pricing screens and unused legacy portals.
- [x] Keep approved interviewer assignments first and move company settings below hiring work.
- [x] Focus interview details without repeating the entire interview list beneath them.
- [x] Keep profile/security/privacy common and remove student fields from staff accounts.
- [x] Verify six live role logins, account/setup/detail navigation, 290 backend tests, 100 frontend tests, production build and lint.

## Easy tester logins

- [x] Verify the old six-role credentials and identify separate local database setup.
- [x] Use memorable role@example.com emails and one demo password, Practice123.
- [x] Create simple accounts automatically on each tester's first demo start.
- [x] Upgrade existing demo logins and repair changed passwords without resetting interview records.
- [x] Keep frontend account choices and advertised credentials consistent with the seed.
- [x] Verify fresh demo data, login repair, all six browser logins and production credential exclusion.

## Connected recruitment flow

- [x] Add explicit owner requests and independent admin approval for companies and colleges.
- [x] Show verified partner directories and mutually accepted company–college connections.
- [x] Support interview requests in both directions before college referral access.
- [x] Add interviewer work postings, consented applications, shortlist and preferred assignment choices.
- [x] Unify student/candidate dashboards, practice tools and recruitment invitations.
- [x] Show complete college roster status, search, pagination and student interview history.
- [x] Keep bundled service/tax/total visible while restricting internal fee and commission detail to admins.
- [x] Add explicit assignment actions, quotation queue, eligibility, conflict and stale-update checks.
- [x] Add non-destructive demo workflow examples and verify real database and browser journeys.
