# Recruitment pilot: configuration and operations

This extends the supported React → FastAPI → MongoDB application. Sign-in opens
the relevant work area. Students and candidates share the same dashboard,
practice tools and **My interviews** inbox. Hiring staff use **Hiring**, college
staff use **Placements**, professionals use **Interviewer work**, and platform
operators use **Administration**. Work sections stay in the URL. Returning from
another tab refreshes status. Accepting an
interview invitation opens that interview; accepting a team invitation opens its
organization.
The full scope, permissions, flows, roadmap and launch decisions are in
[RECRUITMENT_PLAN.md](RECRUITMENT_PLAN.md).

## Simple connected flow

1. **Platform connection:** an administrator shares the company/college signup
   link from **Company & college onboarding**. The owner creates an account and
   organization, supplies identity/contact evidence, and selects **Request
   platform approval**. The administrator verifies the evidence and records an
   approval or a reason for rejection. Owners cannot approve their own organization.
2. **Partners:** an approved company or college opens **Partners & interview
   requests**. The directory shows platform-approved organizations and whether
   they are connected, waiting for a reply, or not connected. Send a connection
   request; a different authorized representative of the other organization must
   accept. Platform approval and partnership acceptance are separate decisions.
3. **Interview request:** the company creates its candidate hiring opening.
   Either partner can request interviews for that opening. The other partner
   accepts before the college receives referral access. Editing an opening cannot
   silently add college permissions. Ending the connection stops future referrals
   and keeps existing interview history and its disclosure rules.
4. **Students:** the college invites students, students accept placement
   coordination and choose employer-sharing consent, and the college records
   screening evidence. A passed, consenting student can be referred to an accepted
   opening. The student then accepts the separate company interview invitation
   and shares availability. **Students & progress** searches and pages the full
   roster, shows cohort totals, and expands each student's interview history.
5. **Interviewer recruitment:** a company opens **Recruit interviewers**, posts
   the domain, expertise, experience and expected work, then reviews applications
   from approved professionals. An application requires conflict and profile-sharing
   consent. Shortlisting makes that professional a preferred choice; it does not
   assign any candidate automatically.
6. **Candidate assignment:** the company opens the accepted candidate's row and
   chooses **Assign interviewer**. Pick a verified, independent professional and
   shared free time, supply the company meeting link, and send the offer. Admin's
   **Assignments awaiting quotation** queue leads to a configured test quotation;
   the company owner approves the total, then the interviewer accepts. Conflicting
   appointments, stale versions and unverified accounts are rejected.
7. **Interview and feedback:** confirm attendance, submit evidence-based evaluation,
   and let the company review and decide. Releasing feedback to the student and
   releasing it to a college are separate controls. College status views exclude
   private practice, resumes, internal hiring notes, meeting links and financial data.

Customer quotations display the agreed interview service amount, tax and total.
Interviewer statements display agreed compensation, deductions and net earnings.
Internal platform fees, commission and margins are available only to authorized
administrators, including through API projections. Calculations and audit records
are retained; all collections and payouts remain in test mode.

## Database and first administrator

Recruitment writes require MongoDB Atlas or a replica set with transaction support.
A standalone server can still run personal practice; recruitment mutations return
an explicit 503 instead of partially saving scheduling or financial records.
No data-destructive migration is used. Startup creates additive `recruitment_*`
collections/indexes. Keep the application database separate from test databases.

For an isolated local development replica set, start MongoDB with a dedicated data
directory and `--replSet`, initialize it once with `rs.initiate()` in mongosh, and
set `MONGODB_URL=mongodb://127.0.0.1:27017/?replicaSet=rs0` when the replica-set name
is `rs0`. Use the actual configured port/name. A local single-node set validates
transactions; it does not provide production redundancy.

Register the operator account normally, then use trusted backend access:

```sh
cd backend
python scripts/recruitment_admin.py operator@example.com --grant
# To remove the privilege:
python scripts/recruitment_admin.py operator@example.com --revoke
```

The CLI records an audit event. There are no default administrator credentials,
client-side role flags, or HTTP privilege-promotion endpoints. Existing sessions
read the current stored privilege. Restrict shell/database access accordingly.

## Company and independent-candidate journey

1. Sign in and verify your email, then create a company through **Workspace setup**
   and request platform approval. Owners can edit billing details and
   invite recruiters or read-only viewers. Identity changes require a fresh
   organization review if the profile was approved.
2. After platform approval, create a hiring opening with a domain, skills, experience, instructions and
   job-related evaluation criteria. Add individual candidates or import CSV with
   `name,email` and optional `round` headers, up to 100 per import.
3. Deliver the private invitation link to its recipient, or use configured email
   delivery. Pending invites can be renewed. Only the verified recipient can
   accept; the invitation is also available in that user's recruitment inbox.
4. The candidate reviews the purpose and disclosure terms, consents and provides
   availability windows. Times display in the browser's local zone and store as
   UTC. Candidates can add alternatives while retaining an existing appointment.
5. Assign an approved professional with matching domain expertise. Supply a future
   time within both calendars and the company's HTTPS meeting link. The system
   rejects candidate/interviewer overlaps across organizations. Reassignment or
   rescheduling creates a new offer requiring acceptance.
6. An administrator creates a quotation from an explicit test policy. The company
   owner approves it; the professional reviews compensation and declares no
   conflict before accepting. Meeting access is then available to authorized
   participants. The platform does not host or record the external call.
7. Participants confirm attendance. The professional submits criterion evidence,
   scores or “not observed”, strengths, development areas and a recommendation.
8. Company staff reviews the evaluation or requests a documented correction.
   Submitted revisions and original role/rubric snapshots remain intact. Compare
   matching rubrics; changed rubric versions require individual review.
9. Record a shortlist/hold/reject/hire decision and separately release feedback.
   Candidate feedback excludes internal hiring notes. The company retains final
   hiring authority; the practice classifier does not rank applicants.

A corrected evaluation requires a fresh company decision. Previously released
evidence and outcomes remain unchanged until another explicit release. The UI
shows whether feedback is current or awaits release. Administrators participating
as candidates/interviewers retain participant controls; another hiring team member
must manage their approvals and review.

Company-provided links are intentionally the first-release meeting mechanism.
Attendance is self-attested; it is not independent proof of presence or duration.
End the actual call in the meeting application. Submitting the evaluation finishes
the professional's work in InterviewSpar.

## Professional and college journeys

Professionals submit experience, expertise, evidence, a professional link and
availability under **Interviewer work**. Administrators manually review external
evidence and record approval/rejection/suspension. Registration never verifies an
interviewer. Applicants cannot approve themselves. Approved professionals can browse
company interviewer opportunities and consent to share an application. Candidate
records remain limited to their assigned interviews and their own compensation; they can accept or decline
offers and raise support cases. Active work prevents profile replacement. New
availability must retain scheduled appointments.

College owners/recruiters invite students to a separate placement roster.
Students consent to placement participation and independently choose whether the
college may share their identity with partner employers. The college records
screening evidence, then refers passed, consented students only to company openings
that have an active, mutually accepted interview collaboration with that college.
A referral creates a separate company invitation;
college staff never receive the student's private invitation token.

Colleges see consented placement progress. Company evaluation evidence is visible
only after company review/release and explicit release to the referring college.
Company meeting links and confidential hiring notes remain excluded.

## Financial test mode

No payment SDK, provider, bank transfer, payment collection or live payout is
enabled. All policies, quotations, statements and events are marked **TEST**.
India/INR is the initial UI configuration. Amounts store integer paise; records
retain currency and precision for future markets.

Authorized administrators enter all test assumptions: base compensation, fixed
or percentage company fee, fixed or percentage interviewer commission, optional
tax/withholding fields, tax basis, supplier identity and treatment notes. Blank
tax fields mean unreviewed/unspecified, not a legal finding of zero tax. Each
saved policy is a new version. Quotes retain their policy and billing snapshots.
Rates and payout schedules are not seeded or inferred.

After owner approval, administrators can record simulated collection success or
failure, approved refund amounts, and simulated payout success or failure. Stable
idempotency keys make retries safe. Failed events do not move the test balance.
Refunds cannot exceed the remaining collection. Cancellations preserve financial
history and do not automatically invent a refund percentage.

The conservative **test settlement guard** requires reviewed work, full test
collection and no open dispute/refund request. These are test invariants, not a
final live commercial contract or payout schedule. Refunds after settled earnings
require a future approved recovery policy. Corrections retain settled status so
they cannot pay earnings twice. Zero-value collections are also protected from
repricing. Support cases are available to actual interview parties; only admins
resolve them with a written record.

Test statements include service, supplier/customer, state, tax-review fields,
fee/tax/withholding breakdowns and scoped transaction history. They explicitly
state that no money moved and **are not valid GST tax invoices**. No IRN,
e-invoicing, tax return, TCS/TDS determination or legal compliance is claimed.
Company views exclude interviewer deductions; interviewer views exclude company
charges. Audit details follow these same boundaries.

## Delivery, recovery and operating limits

Reuse the existing `PUBLIC_APP_URL` and `SMTP_*` configuration for invitation
email. The public URL must identify the frontend origin. If SMTP is unavailable,
the API returns an actionable error and manual/in-app invitations still work.
Queued email is not described as delivered; operator records retain send/failure
timestamps. No email is sent by the acceptance tests.

Stale interview/profile/opening versions return 409. Refresh and review the
current record before repeating an action. A failed form keeps its values.
Revoked members lose organization access without changing their personal account.
Suspended professionals cannot accept, evaluate or receive new assignments.
Suspended organizations cannot make further normal organization writes or accept
invitations. Existing records remain available for review and disputes.

Lists are bounded (usually 100 records); company interview lists support loading
more. This pilot has not established high-volume search, large-roster analytics,
background-job delivery guarantees, distributed rate limiting or load capacity.
Audit/ledger records are append-only through the API, not tamper-proof against a
database administrator. Back up and restrict database access.

Before real candidates or money: agree organization verification requirements,
interviewer contracts/confidentiality and service standards; choose the supplier
and fund-flow model, provider, KYC and tax treatment; define cancellation/refund,
no-show, dispute and payout policies; agree data retention, candidate withdrawal,
account erasure, legal holds and backup deletion; verify incident handling,
monitoring, backup restoration and provider/browser acceptance. Recruitment
retention/erasure is not automatically implemented. No biometric or practice
observation is repurposed as a hiring score.

## Verification commands

### Booking, updates and quality

Company staff can search and filter the complete interview list before paging;
candidate and professional lists have independent paging and upcoming-first order.
The workspace keeps a small preview only; its landing flags check all bookings.
Openings can be searched and copied into organization-scoped reusable templates.
Templates copy role requirements and evaluation criteria, never candidates,
college partner permissions, decisions or private notes. Applying a template
leaves all fields editable and does not alter existing interview snapshots.

Choose a professional and use **Find available times** to intersect both people's
availability. Suggestions exclude current conflicts over the next 30 days.
Saving the assignment still checks expertise, independence, approval, availability
and concurrent appointments transactionally. Local time and its timezone are
shown in the UI. Confirmed participants and the hiring team can download a private
calendar file. Re-download after rescheduling; importing a file is not calendar
synchronization. Cancelled confirmed bookings produce a cancellation update.
No calendar invitations are sent automatically.

**Updates & email preferences** contains booking/confirmation/cancellation,
evaluation-review and released-feedback updates. Updates are written in the same
transaction as the triggering action. Access is checked again when reading and
sending, so revoked company access or college feedback sharing does not keep
disclosing activity. Private hiring decisions and internal notes are never copied
into update messages. Reassigned former interviewers receive only a generic
assignment-change notice, without a booking link or restored access.

Email updates are off by default. A verified user may opt in; only new events
after opt-in enter the delivery outbox. Configure the existing `SMTP_*` values and
`PUBLIC_APP_URL` to deliver. The API runs a leased outbox check every 30 seconds;
failed sends retry with backoff, up to five failed attempts. SMTP delivery is
at-least-once: an interrupted send can be duplicated. Failed emails never remove
in-app updates. No live emails are sent during isolated acceptance checks.

After approving an evaluation, company staff can record a private interviewer
quality review with observed evidence, job relevance and professionalism ratings.
Candidates and colleges cannot read those reviews. The interviewer can view their
reviews, and administrators can inspect aggregate dimensions. Each interview
counts once using its latest reviewed revision. These dimensions are coaching
information; they do not automatically rank, suspend, or select anyone.

Public Terms/Privacy and signup acceptance configuration are documented in
[POLICIES_AND_DATA_REQUESTS.md](POLICIES_AND_DATA_REQUESTS.md). Configure actual
operator/contact/eligibility/retention details before a public launch. Requests
are private manual work items, not automatic account erasure.

Normal checks use the existing virtual environment:

```sh
cd backend
python -m unittest discover -s tests -p 'test_*.py'
cd ../frontend
npm test
npm run build
npm run lint
```

For real transaction acceptance and a separate manual browser fixture, set
`MONGODB_URL` to a **local test replica set**, then run from `backend`:

```sh
python tests/live_recruitment_check.py
python tests/recruitment_preview.py
```

The API runner verifies and deletes its disposable database. The preview builds
the production UI, starts isolated API/preview processes, and seeds synthetic
verified accounts plus one offered interview. It disables mail/AI/execution
providers. Open the printed origin; the printed temporary fixture file contains
the test accounts, role names and interview identifiers. Continue through quote
approval, attendance, evaluation, feedback, cases and test finance. Create a
college or team invitation to verify those paths. Stop with Ctrl-C to clean up
the preview services, synthetic database and account file. Do not open a real
meeting or enter real candidate/payment data into this disposable preview.
Preview URLs and credentials are temporary. Keep this command running in your
own terminal while testing; old links stop working when their preview ends.

The participant screens were verified with the managed browser. Standalone Chrome
automation stalled locally during role handoffs; no full automated recruitment
browser pass is claimed. Existing student-flow Chrome checks passed separately.
Local acceptance does not establish production readiness.
