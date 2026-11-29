# Pilot policies and private requests

Public `/terms` and `/privacy` explain the current practice and recruitment pilot.
`/privacy/requests` requires sign-in and provides a private request/history screen.
Contact and signup link to these pages; personal information should never go into
the public GitHub issue tracker.

## Operator details

Set the following in `backend/.env` from reviewed business facts:

- `POLICY_OPERATOR_NAME`, `POLICY_OPERATOR_ADDRESS`
- `POLICY_SUPPORT_EMAIL`, `POLICY_PRIVACY_EMAIL`, `POLICY_GRIEVANCE_EMAIL`
- `POLICY_ELIGIBILITY_TEXT`: the approved age/guardian eligibility rule
- `POLICY_RETENTION_TEXT`: the approved retention, erasure, legal-hold and backup policy

Blank fields are visibly awaiting confirmation, with a private request link.
No fictitious company, contact, refund window, retention period, commission or
payout schedule is supplied. A configured contact is public information: never put
credentials into these fields. `GET /api/policies` exposes only this allowlist and
current policy versions. It does not expose SMTP or provider settings.

These pages describe the implemented pilot; they are not a legal-compliance
certificate. The operator must complete its Indian launch review, confirm its
identity and contacts, approve eligibility/guardian handling, and establish a
working retention/deletion process before public commercial use. No automated
guardian verification or complete recruitment erasure is implemented here.
The official DPDP Rules have phased commencement; see the [MeitY Gazette](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf).
The text deliberately does not present every future provision as already in force.

## Signup acceptance

New signup requests must send `accepted_terms: true`, `terms_version`, and
`privacy_version` matching `app/policies.py`. Missing/false acceptance returns 422;
an old version returns 409 before an account is inserted. The frontend loads the
versions, requires an explicit unchecked agreement, and clears agreement on a
version conflict so the user can review again.

The user document's `policy_acceptance` records both versions, server UTC
`accepted_at`, and `source: signup`. Do not backfill this as accepted for existing
users. Their login remains available, and no acceptance is inferred retroactively.
This record does not enable AI, camera, microphone, resume, interview saving, or
candidate sharing permissions. Those remain separate purpose-specific controls.

Whenever policy text or material configured business terms change, review and bump
the matching code version, update the public page's fallback version/date, and
deploy the frontend and API together. This release requires current acceptance on
signup; it does not add automatic reacceptance for existing accounts. Request new
permissions before introducing a new processing purpose or commercial obligation.

## Manual request flow

1. The signed-in user selects access, correction, deletion, withdrawal or complaint,
   writes a short message, and submits. No attachments or sensitive IDs are needed.
2. The user sees a reference, Received status and an explicit explanation that no
   data has automatically been erased or changed.
3. An authorized platform administrator signs in to `/privacy/requests`, chooses
   **Manage platform requests**, and reviews the queue. This uses the existing
   trusted `recruitment_admin: true` privilege; users cannot grant it to themselves.
4. The operator actually performs and verifies the approved work outside this
   request recorder. Any retention requirement or reason for refusal must be
   explained in the response visible to the user.
5. The operator records In review, Resolved or Declined with a meaningful response.
   Version checks reject stale updates. Response history is kept in the same
   document; closed requests cannot silently be rewritten. A further matter can
   be submitted as a new request.

Users can list only their own requests. The all-user queue and response endpoint
require the administrator privilege. Histories support 20-row pages. Request
messages and replies are not public. This screen does not automate exports,
deletions, consent withdrawal or legal deadlines, and does not send request emails;
operators must monitor the queue during the pilot. Use a dedicated, reviewed
support/grievance channel for a commercial launch.

## Payments and meetings

The pages keep recruitment collection, transfers and payouts disabled. Simulated
quotes and earnings do not establish real debt or a payout promise. Test statements
are not tax invoices. Real finance needs an approved provider and reviewed business,
tax, cancellation/refund, no-show, dispute and settlement rules.

Company-provided meeting services have their own access and recording controls.
InterviewSpar does not host or record recruitment video meetings. Do not add a
recording feature without a separate notice, permission, access, retention and
deletion design.
