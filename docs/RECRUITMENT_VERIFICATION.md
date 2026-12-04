# Recruitment verification record

## Release controls and expressive light UI — 4 December 2026

- 353 backend unit/HTTP tests, 112 frontend tests and 3 ML tests passed.
  Build, selected Python correctness checks and frontend lint passed; legacy
  component warnings and the lazy face-model bundle warning remain.
- 19 disposable replica-set acceptance groups passed, covering CSV error preview,
  atomic/retried imports, learner withdrawal, ownership handover/replay checks,
  request alerts/reminders, admin configuration, service diagnostics, encrypted
  MFA enrollment, challenge/recovery reuse, mandatory admin setup, account-wide
  attempt limits, confirmed erasure/holds, late-write cleanup and encrypted restore.
- Additional security regressions reject MFA mutations after password/session
  changes, recheck admin enforcement, prevent restored JWT-generation collisions,
  and stop oversized backup cursors before reading the entire collection.
- The six-role browser suite passed all 10 journeys, including CSV confirmation,
  sharing persistence, admin diagnostics and account/privacy review screens.
  Local Chrome's graphics crash was resolved with the custom-browser GPU flag;
  tests run with reduced motion through the actual API and real request limits.
- Managed visual checks covered the homepage, interactive preview tabs, auth,
  student dashboard, preparation, company, college, interviewer and admin pages.
  Phone layouts were inspected at 320/390 widths, with 3px keyboard focus and
  locally loaded fonts. The final palette uses neutral ivory with distinct coral,
  blue, lilac and mint accents; headings mix Manrope and selective DM Serif Display
  italics while body/data text stays in Inter. Decorative artwork carries no scores.
- Existing recruitment runners also passed 35 transaction groups, 13 listing/template
  groups, 18 connected workflow groups and 34 demo-account groups. No production
  database was selected for writes or cleanup; no real payment, email, meeting or
  AI service was contacted by acceptance runners. The persistent local demo is retained.

Production SMTP, MFA secrets, backup storage/schedules and reviewed operator/retention
policies remain deployment configuration. Payments stay disabled. CI configuration now
runs the database and browser checks; local results do not claim a completed remote
GitHub Actions run. Older sections below describe their historical verification.


## Connected workflow follow-up — 2 December 2026

The current release adds independent platform approval, bilateral company–college
connections, opening-specific interview collaboration, professional opportunities
and applications, unified learners, full college status/history and audience-scoped
financial presentation. It retains external company meetings and test-only finance.

- **337 backend tests** and **110 frontend tests** passed; frontend production build
  and lint passed with existing warnings.
- The updated recruitment acceptance runner passed **35 groups**, listing/templates
  passed **13 groups**, and the connected workflow runner passed **18 groups**.
  The latter includes two-way requests, independent acceptance, current approvals,
  consent/referral, applications/shortlist, explicit assignment, quotations,
  evaluation/release, 106-student paging, older-round history and revocation.
- The demo runner passed **34 groups** plus the reserved-database guard, including
  fresh account creation, credential repair, additive workflow examples and
  preservation of edited records. All acceptance databases were disposable and
  cleaned; no real email, meetings, AI calls or payments were used by these runners.
- Managed browser checks confirmed the company partner directory and connection,
  college cohort/status table and two-round history, shared student/candidate
  navigation, admin onboarding/quotation queues, an interviewer application with
  sharing/conflict consent, company shortlisting, the preferred candidate-assignment
  option, and company quotation service/tax/total without internal fee line items.

The server rejects unilateral partner permission changes, self-approval,
cross-organization access, stale updates, ineligible/conflicted experts and new
work without current platform approval. Offer acceptance rechecks current company
and interviewer approval; an interviewer may still decline after losing approval.
Existing interview records retain their original rubric and sharing controls.

Verified locally on 29 November 2026, on branch `b3`. This is a usable pilot,
not a claim of production deployment, legal compliance or live settlement.

## Automated checks

| Check | Result |
| --- | --- |
| Backend unit/HTTP regression suite | 210 passed |
| Frontend unit/component checks | 78 passed |
| Production frontend build | Passed; large-chunk notices remain |
| Frontend lint | Passed with existing legacy warnings; no new recruitment warnings |
| Real replica-set recruitment acceptance | 29 grouped journey checks passed |
| Existing student spoken/coding Chrome regression | 17 checks passed |
| Trusted operator bootstrap/revocation | Verified against a separate disposable database, including audit and immediate access revocation |
| Standalone MongoDB fallback | Verified: recruitment writes return 503, no partial organization is saved, and personal practice remains available |

The replica-set runner verifies real transactions rather than database doubles:
recipient-bound and verified-email invitations, duplicate-import rollback,
candidate consent, stale edits, cross-midnight availability, overlapping concurrent
company bookings, private meeting access, manual professional approval,
owner-approved quotations, integer money, idempotent/retried ledger actions,
reviewed/revised/released evaluations, confidential notes, disputes, refunds,
settlement replay, zero-value charges, immutable pricing/billing snapshots,
college referrals and consent refusals, no-shows, changing professional affiliations,
and membership revocation. College participation uses the actual college name.
It also confirms that personal practice remains available.

## Participant screens

Company creation, custom opening/rubric, candidate invitation, verified candidate
acceptance with multiple availability windows, professional application/approval,
and assignment were exercised in Chrome at desktop and mobile sizes.

Standalone Chrome automation repeatedly stalled during account handoffs in this
environment. A full automated recruitment browser pass is **not** claimed.
The remaining screens were verified through the managed browser using an
API-seeded offered interview in a separate disposable database:

1. Administrator creates the quotation; company owner reviews and approves it.
2. Professional sees compensation without company charges, declares conflicts,
   accepts, and receives the company meeting link.
3. Both participants confirm attendance; the professional submits evidence,
   criterion ratings, strengths, development areas and private notes.
4. Candidate cannot see the unreleased evaluation.
5. Company reviews, shortlists and releases feedback; candidate receives guidance
   without internal hiring notes.
6. Candidate files a dispute; test collection is recorded; attempted settlement
   is rejected while the dispute is open.
7. Administrator resolves the case, records a failed test payout and a successful
   retry, and views the correctly labelled test statement/history.
8. College creates its organization, invites a student, receives placement and
   employer-sharing consent, screens the student, and refers only to a company
   opening that explicitly authorizes the college. The student receives a
   separate company invitation.
9. Company invites a viewer; recipient accepts. Viewer can read progress and
   cannot manage the team or invite candidates.
10. Mobile college/viewer pages have no document-level horizontal overflow.
11. A saved opening retains a visible, dismissible confirmation after its form
    refreshes. This fixes the transient confirmation observed during review.

The external meeting was not opened. Attendance was deliberately synthetic;
there was no real interview, hiring decision, email, payment or payout. No
production/personal collection was used. Fixture databases, temporary account
files and preview/API services were cleaned after verification. The manual
preview tool can reproduce this setup.

The 17 student regression checks cover role requests, short HR setup, timer
pause/extension, draft preservation, failed finish recovery, saving a spoken
answer before completion, and saving code before finishing. Speech/media were
synthetic; a live Judge0 provider was not configured for this check.

## Scope still requiring production acceptance

Real candidate onboarding, SMTP delivery, external meetings, provider selection
and KYC, tax/supplier model, legal invoices, cancellation/refund/payout policies,
retention and erasure, backup restoration, incident handling, distributed limits
and load capacity require their own approved deployment validation. Live finance
is disabled by the API schema and implementation, not merely hidden in the UI.
No provider is selected or integrated. See [operations](RECRUITMENT_OPERATIONS.md)
and the [full plan](RECRUITMENT_PLAN.md).

## Follow-up flow corrections

The review fixed participant/admin overlap and decision disclosure. An admin who
is the candidate or interviewer retains participant controls and cannot approve
or review their own interview. Corrected evaluations reset the company decision;
previously released evidence and outcomes remain paired until explicitly released
again. New private decisions cannot leak through an older released report.

Recruitment now selects a relevant initial workspace and pins it in the URL;
explicit tab choices stay intact. Accepted candidate invitations open their
interview, while team invitations open their organization. Details scroll into
view and receive keyboard focus. Returning to the page refreshes data without
polling. Drafts are keyed to their relevant saved data, not unrelated booking
versions. Authorization/not-found failures remove cached records; temporary
read failures retain editable same-record data with retry guidance.

Direct managed-browser checks confirmed automatic interviewer landing, detail
focus, one-time attendance confirmation, and an evaluation draft surviving a
support-case update that changes the booking version. A second-tab sign-out
removed the private form and showed sign-in recovery. Accepting a viewer invite
opened its organization immediately without candidate-management controls.

Empty interviewer, pricing and college-partner lists explain the next step.
Release controls distinguish a new revision/decision awaiting release and retain
the college-sharing choice. The updated build and lint checks passed with existing
legacy warnings. Live finance and production gates remain unchanged.

## Speed, booking and policy release — 29 November 2026

- Backend: 251 unit/HTTP tests passed, including scheduling boundaries, versioned
  acceptance, private data requests, notification audiences/outbox retries and
  private interviewer quality reviews.
- Frontend: 86 unit/component checks passed; production build and lint passed
  with existing legacy warnings only.
- Real replica-set acceptance: 35 recruitment groups passed using a disposable
  local database and synthetic accounts. Checks cover overlapping-slot access,
  private calendar export, notification ownership/read markers, quality review
  privacy/duplicates, full feedback and test-finance lifecycle, simulated SMTP
  failure/retry, and unchanged personal practice availability.
- Separate database acceptance: 13 listing/template groups passed using 137 scoped
  interviews across 6 pages and 30 templates, covering older matches, literal search,
  upcoming order, tenant/role boundaries, template reuse/deletion and snapshots.
- Managed-browser checks: public Terms render in the established light theme;
  template save/reuse keeps editable fields; selecting a suggested shared slot
  fills local times and saves a reschedule; candidate receives/read-marks an update
  and sees current time without premature meeting access; private request creates
  a manual work item; signup exposes Terms/Privacy agreement and separate device/
  AI/sharing permissions. The checked signup page had no horizontal overflow or
  captured browser console errors. No real account signup agreement was accepted
  in the browser; server acceptance was tested using synthetic API fixtures.
- Frontend production entry JavaScript decreased from 566.60 kB to about 242 kB;
  heavy interview/editor/face-analysis screens are separate lazy chunks. This is
  bundle evidence, not a measured production latency or load-capacity claim.
- Actual SMTP recipients, video meetings, execution providers, payments and
  payouts were not contacted. Operator/contact/eligibility/retention and live
  commercial policy decisions remain explicit configuration/launch work.

## Real coding-runner follow-up

The stopped dedicated local Judge0 VM was restored, its full disk expanded while
preserving cached images, and its generated service credentials rotated. The
backend's ignored local configuration now points to that token-protected
loopback-only runner. Missing/old tokens are rejected, and execution networking
cannot be enabled by a submission. Other deployments must configure their own
reachable isolated runner; this local setup is not a public production service.

Real execution revealed a Base64 newline incompatibility hidden by protocol
fixtures. The adapter now accepts only ASCII whitespace around/wrapping encoded
stdout and diagnostics, with strict validation and bounded outputs retained.
It also handles queued submissions, deadline-aware incremental responses, and
bounded configurable connection waits without changing program resource limits.

The complete API check passed: screenshot exercise 2/2 samples in JavaScript and
Python, observed wrong-answer outputs, hidden-test grading, and saved feedback.
The managed browser then confirmed **Run samples: 2/2 passed**, submission, and a
saved report showing **Sample 2/2 · Hidden 3/3** with worked solution/retry controls.
The browser check used no physical camera/microphone. Final checks passed:
272 backend tests and 86 frontend tests, production build, and lint with existing
legacy warnings. Actual JavaScript and Python infinite-loop probes both returned
Time Limit Exceeded as observed evaluated failures. No real money moved.
