# Recruitment verification record

Verified locally on 29 November 2026, on branch `b3`. This is a usable pilot,
not a claim of production deployment, legal compliance or live settlement.

## Automated checks

| Check | Result |
| --- | --- |
| Backend unit/HTTP regression suite | 206 passed |
| Frontend unit/component checks | 68 passed |
| Production frontend build | Passed; large-chunk notices remain |
| Frontend lint | Passed with existing legacy warnings; no new recruitment warnings |
| Real replica-set recruitment acceptance | 27 grouped journey checks passed |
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
