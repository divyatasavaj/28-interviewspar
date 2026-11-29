# InterviewSpar recruitment expansion

## Confirmed scope and repository findings

The supported product calls itself InterviewSpar in README, Brand, API, and routes.
This expansion keeps that name and the existing React 19/Vite, FastAPI, PyMongo,
and MongoDB application. Main entry points are frontend/src/App.jsx and backend/main.py.
Authentication already uses Mongo users, bcrypt, JWT token-version revocation,
email verification, and recovery. Preparation interviews have owned session state,
code execution via optional Judge0, consented observations, and reports. Their
heuristic scores are unsuitable as automatic hiring decisions.

Legacy CompanyPortal, DeveloperPortal, AdminPanel, Express marketplace routes,
and socket relay are unmounted prototypes with simulated identities/payments.
They cannot supply production authorization, settlement, or interview delivery.
We reuse current authentication, email transport, design tokens and API errors,
and preserve the practice question catalogs. Recruitment has its own human-reviewed records and permissions
so an employer cannot read a student's private practice history.

The user confirmed company-provided meeting links for this release, initial
operation in India/INR, configurable fees/commissions, and provider-independent
test finance. Live collections, transfers, and payouts must remain disabled.
Razorpay Route and Cashfree Easy Split are possible future providers; neither is
selected or integrated.

## Stakeholders and permissions

| Participant | Scope |
| --- | --- |
| Candidate | Own verified-email invitations, consent/availability, assigned meeting, authorized released feedback, own cases |
| Company owner | Own organization/team, openings, rubrics, invitations, assignments, quotations, comparisons, decisions |
| Company recruiter | Own organization's openings and candidate workflow; owner retains financial approval/team administration |
| Organization viewer | Own organization's read-only recruiting information; no mutations or team changes |
| College staff | Own organization/placement roster, screening, authorized partner openings and referrals; no unrestricted company evaluations |
| Interviewer | Own application/availability and assigned interviews only; approval is operator-controlled and can be suspended |
| Platform administrator | Explicit database-backed privilege, verification, oversight, test finance, disputes and audit records |

One account can hold memberships in several organizations and separately be a
candidate/interviewer/admin. Roles never come from signup parameters or JWT
claims supplied by the client. Organization membership is checked on each API
operation. There are no seeded default admin credentials. An operator CLI grants
the first administrator to an existing account.

## End-to-end journeys

1. Company owner creates an organization and invites verified-email teammates.
   Invitations expire, are bound to their recipient, and can only be accepted once.
2. Owner/recruiter creates an opening with experience, skills, instructions, and
   a custom rubric. Each criterion has a name, evidence guidance, and its own scale.
3. Candidates are entered individually or in a validated import. Each round is a
   distinct invitation. A job/rubric snapshot is retained with the interview.
4. Candidate reviews the employer, purpose, information-sharing terms and feedback
   policy, then accepts or declines. Acceptance requires verified email and consent,
   and supplies suitable time windows. Employers receive no private practice data.
5. Interviewer submits experience, expertise, professional links and availability.
   An administrator records manual verification evidence before approval. Applicants
   cannot approve themselves. Conflicts of interest must be declared per offer.
6. Company staff chooses an approved professional, time within both availability
   windows, and a company meeting URL. Overlapping interviewer/candidate bookings
   are rejected across organizations. Rescheduling requires renewed acceptance.
7. Admin provides a versioned quotation using an explicitly configured test pricing
   policy. Company owner approves the cost; interviewer sees gross/net compensation
   and fees before accepting the offer. Payments remain visibly in test mode.
8. Candidate and interviewer receive authorized meeting details. They join the
   supplied meeting service; the platform records attendance confirmations and
   workflow status. Native WebRTC, cloud recording, and automated proctoring are
   future integrations, not substitutes silently presented as working.
9. Interviewer records rubric evidence, observed or unobserved scores, strengths,
   gaps and a recommendation. Submitting freezes that revision. Changes require a
   documented revision/correction workflow with audit history.
10. Company compares evidence and makes a shortlist/reject/hold/hire decision.
    Only company-authorized feedback is released to the candidate. A college sees
    only consented placement progress and explicitly shared released feedback.
11. Parties can raise a complaint/dispute. Admin records resolution. Test collection,
    refund and payout events validate the financial lifecycle without moving money.

A college can independently maintain a consented student roster, record initial
screening, and refer eligible students to an opening that names it as a partner.
Company-created candidates bypass this college route entirely.

## Architecture, models, and consistency

Add a /api/recruitment router and service package to the supported FastAPI app.
Keep organization, membership/invitation, professional application, opening,
placement-roster, interview booking, pricing-policy, ledger-event, case, and audit
collections separate from preparation sessions. Use immutable snapshot fields for
job criteria and quotations. Unique compound indexes prevent duplicate members,
recipient/round invitations, and repeated financial event keys. Collection names
are prefixed recruitment_.

Scheduling and finance touch several records. These operations use MongoDB
transactions with resource revision documents to serialize overlapping scheduling
attempts and compare-and-set versions to prevent stale updates. Existing practice
works on standalone MongoDB; recruitment writes require a replica set or Atlas.
This is a necessary consistency dependency, not a migration to another stack.
Additive indexes/collections leave current users and saved practice data intact.

Use UTC instants for storage with browser-local date/time display. Meeting URLs
must be HTTPS and cannot contain credentials; no server-side URL fetching occurs.
Candidate/interviewer identity, status, current membership and assignment scope
are validated server-side. List endpoints paginate/bound results and project
recipient-specific fields. Private verification notes, internal evaluations,
meeting links, and finance details remain limited to their authorized audiences,
including in workspace/list responses.

Mutations write an audit event in the same transaction. Financial events are
append-only, require stable idempotency keys, and cannot be edited or deleted by
clients. Optimistic versions protect quotations, decisions and evaluation revisions.
External email is sent only after commits; failure preserves an in-app invitation
and permits manual delivery/retry rather than falsely marking it delivered.

## Financial workflow and India readiness

Use integer minor currency units, INR/paise initially, with currency and precision
stored in each pricing version and quote for future expansion. Authorized admins
configure base interview fees, company fees, interviewer commissions, and explicitly
reviewed tax/withholding fields. There are no live defaults for rates or schedules.
Every quote retains the pricing version, fee/tax breakdown, interviewer's net,
company approval and currency. Changing a policy cannot silently change an offer.

All financial operations in this release use mode=test. Test collections, payouts,
refunds and statements are labelled consistently in UI/API/exports. A paid test
record never represents a real bank transfer. Completed interview earnings and
settlement status are separate concepts. Cancellation does not invent a refund
percentage; admins record an explicit approved refund within the available balance.
Open disputes hold settlement. Duplicate callbacks/actions cannot double-settle.

Indian finance profiles/statement snapshots account for legal names, addresses,
GSTIN where applicable, invoice date/number, service description/SAC, place of
supply, taxable amount, tax components and reverse-charge declarations. Only
clearly labelled test statements are generated. Live tax invoices, IRN/e-invoicing,
GST/TCS/TDS applicability, supplier-of-record model, tax registration, reconciliation,
contractor obligations and return/reporting duties need qualified review once
business structure and provider are chosen. No tax rates are inferred from this plan.

Primary references checked for this design:
- CBIC Rule 46 invoice particulars: https://cbic-gst.gov.in/pdf/amended-01012022-CGST-Rules-2017-Part-A.pdf
- Income Tax Department section 194-O material: https://wm.incometaxindia.gov.in/w/section-194-o-7
- CBIC GST invoice circular: https://taxinformation.cbic.gov.in/view-pdf/1003256/ENG/Circulars

These identify review topics and data needs, not a determination that a particular
tax or rate applies to this business. Historical guidance may be amended.

## UI and operational design

Add a Recruitment entry alongside personal preparation. Its navigation distinguishes
My invitations, Organizations, Interviewer work, and Administration based on actual
permissions. Use the existing muted light palette, clear tables, scoped detail
views, explicit action forms, loading/retry feedback, and mobile-safe controls.
Do not create parallel login/signup or simulated revenue dashboards. Show a
persistent test-finance label and explain the company-controlled feedback policy
before candidate consent.

## Implementation roadmap and acceptance

- [x] Inspect supported/legacy systems; confirm meeting and initial finance direction.
- [x] Phase 1: organizations, scoped team invites, professional application/verification,
  openings/rubrics, candidate consent, college screening/referrals, audit history.
  Acceptance: cross-account isolation and a full invitation-to-accepted-candidate path.
- [x] Phase 2: availability/assignment, conflict-safe scheduling, meeting access,
  human evaluation/revisions, company comparison/shortlisting, controlled release.
  Acceptance: a verified professional can evaluate an accepted candidate; neither
  an unrelated org nor an unassigned interviewer can access the record.
- [x] Phase 3: versioned pricing, transparent quotes, owner approval, test ledger,
  earnings, cancellation/refund/dispute/settlement, test statements.
  Acceptance: no real payment route exists; duplicate/racing actions preserve balances.
- [x] Phase 4: connected responsive UI, API/MongoDB/browser journeys, regression tests,
  deployment/operator documentation, coherent commits and verification record.
- [ ] Production gate: selected provider, business/KYC verification, legal/tax review,
  retention/deletion and recording policy, incident response, backup/restore and
  load testing, service monitoring and actual email/media/provider acceptance.

Future enhancements include calendar-provider sync, managed video rooms, shared
recruitment coding workspace with isolated execution, reviewer calibration,
demand-based interviewer matching and reporting. Their contracts should extend
these records rather than duplicate identities or billing.

## Failure and verification strategy

Exercise recipient mismatch, unverified identity, expired/reused invites, revoked
memberships/verification, missing consent, incorrect rubric evidence, confidential
feedback before release, reassignment, crossing-midnight/overlapping slots,
concurrent acceptance and schedule updates, no-shows, incomplete evaluations,
duplicate imports, quote-policy changes, ledger idempotency, over-refunds,
double payouts, unresolved disputes, unavailable email, refresh and failed writes.

Use existing backend/frontend checks plus opt-in disposable replica-set MongoDB
journeys for transaction/race tests, and Chrome journeys for each participant.
No test uses personal application collections or moves money. Record actual
verification separately from production dependencies.

See [the verification record](RECRUITMENT_VERIFICATION.md) for completed checks,
managed-browser acceptance and the standalone Chrome automation limitation.
