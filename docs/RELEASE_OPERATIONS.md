# Release workflow and operator guide

The new work stays on the existing account, recruitment and privacy pages. Student
and candidate accounts keep the same learning journey. All financial activity
continues in test mode.

## Short verification flow

Run `.venv/bin/python backend/scripts/run_demo.py`. On Windows use your virtual
environment's Python executable. All six example accounts use `Practice123`:
`student@example.com`, `candidate@example.com`, `company@example.com`,
`college@example.com`, `interviewer@example.com`, `admin@example.com`.
These public credentials exist only in the explicit, isolated demo database.

- **Company / college:** the pending-actions card links to requests, applications,
  invitation responses and evaluations. Updates recheck current permissions before
  displaying or emailing any item.
- **College → Students & progress:** open “Import students from CSV”. Use `name,email`
  headers. Preview reports every row's errors, file duplicates and existing roster
  entries. Confirm creates the whole batch transactionally, without sending emails.
  Repeated confirmation cannot create a second batch. Refresh the preview after
  editing the file. Send individual invitations from the existing invitation controls.
- **Student → My interviews:** save future employer-sharing choices under college
  participation. Leaving placements stops referrals and revokes this college's access
  to existing interview progress and feedback. Independently accepted company
  interviews and required historical company records remain. Existing recipients
  cannot be made to forget information already received.
- **Company / college → Settings & team → Organization ownership:** invite the
  successor to the team, then request handover with the owner's current password.
  The named, verified recipient accepts with their own password within 48 hours.
  The old owner becomes a recruiter. Administrators cannot accept on either person's
  behalf. The owner can cancel; expired requests can be replaced.
- **Admin:** configure request response targets and reminders. Pending/overdue guidance
  never assumes consent or changes a decision automatically. “Service readiness &
  monitoring” shows database readiness, provider configuration, admin security,
  notification failures and recorded backups. Email remains opt-in and needs SMTP.
- **Account → Profile:** enable authenticator sign-in and save the once-shown recovery
  codes. Each recovery code works once; replacement invalidates the old set. Password
  reset does not remove the second factor. Admin enforcement is configurable.
- **Privacy & data requests:** create a deletion request, review its plan, then confirm
  with the account password and `DELETE MY ACCOUNT`. New activity pauses. The user
  can cancel. An administrator reviews blockers, holds and retained narrative evidence
  before executing actual erasure. A normal status update cannot mark confirmed erasure
  complete. The last administrator, organization owners and active interviews/cases
  need resolution first. A bounded background sweep removes late private writes from
  requests already in flight when deletion was confirmed. Review retention wording and operator responsibilities before
  public release; this implementation does not set a statutory retention period.

## Fresh-PC checks

Install the backend requirements and run `npm ci` in `frontend`. Use Node 22.12+
(or another supported Vite runtime) and Python 3.11+.

```sh
.venv/bin/python backend/scripts/check_setup.py \
  --mongo-url 'mongodb://127.0.0.1:27037/?replicaSet=interviewspar_demo' \
  --database interviewspar_demo
```

This command reads only the explicitly supplied database. It does not seed, reset,
execute candidate code, send messages or print connection credentials. Recruitment
requires a replica set or Atlas; a standalone server supports personal practice
but fails recruitment readiness. `/api/health` is process liveness; `/api/ready`
checks a reachable writable transactional database and returns 503 when unavailable.
Detailed `/api/operations/status` is administrator-only. Configuration does not prove
that SMTP delivered a message or that a code runner executed a test: verify those
through actual opt-in delivery and a sample run. Optional providers can stay disabled
in a local demo.

## Admin security

Generate a random Fernet key using the command in `backend/.env.example`. Put it in
`MFA_ENCRYPTION_KEY`, keep it separate from database access and backup keys, and retain
it securely for recovery. Set `ADMIN_MFA_REQUIRED=true` before a public pilot. The
next password login of an unenrolled administrator permits only the restricted
setup challenge, not normal API access. Challenge expiry, per-account throttling,
TOTP replay checks and single-use recovery codes apply. Account setup requires a
transactional database. The local demo automatically keeps its own persistent MFA
key under ignored `backend/.demo/`; admin enforcement stays optional for testing.
No script enrolls or changes an existing person's authenticator automatically.

A trusted operator may explicitly set `admin_password_only_login=true` on one
administrator account when its owner requests password-only access. This private
account setting is not accepted by signup or profile updates. Disable any existing
factor, clear pending enrollment and increment `token_version` in the same audited
transaction. Remove the exception to restore mandatory enrollment. Other accounts
retain the configured administrator policy.

## Encrypted backup and isolated restore

For small installations the included snapshot tool caps plaintext at 64 MB. It
reads records in a MongoDB snapshot transaction and includes index definitions.
It refuses an oversized snapshot rather than producing a partial backup. For larger
installations use managed MongoDB snapshots or an operator-managed `mongodump`
workflow with authenticated encryption, access controls and the same restore checks.
The local test below does not certify an external backup service.

Supply `BACKUP_ENCRYPTION_KEY` through your secret manager or the operator's private
environment. Supply the source connection in `BACKUP_MONGODB_URL` so credentials
are not placed in command-line arguments. Generate it separately from the MFA key and store a recovery copy
separately from the encrypted files. Never commit keys, database URLs or backups.
The files are exclusively created with owner-only permissions. Existing files cannot
be overwritten. Choose unique paths outside the repository.

```sh
.venv/bin/python backend/scripts/database_backup.py backup \
  --database "$BACKUP_SOURCE_DATABASE" \
  --file /private/path/backup.isbackup

# Export the CURRENT erasure journal after the selected backup, immediately before restore.
.venv/bin/python backend/scripts/database_backup.py export-erasures \
  --database "$BACKUP_SOURCE_DATABASE" \
  --file /private/path/current.isjournal

.venv/bin/python backend/scripts/database_backup.py restore \
  --uri 'mongodb://127.0.0.1:27037/?replicaSet=interviewspar_demo' \
  --database interviewspar_restore_rehearsal \
  --file /private/path/backup.isbackup --erasures-file /private/path/current.isjournal
```

Restore accepts only a new, empty `interviewspar_restore_*` loopback database. The
source names and journal timestamps must match. The tool verifies authentication,
record counts and index recreation, reapplies later account erasures, revokes stored
sessions and pending invitation/reset links, and leaves the result isolated. A failed
restore can leave an incomplete isolated target; review and remove only that target
before retrying in another empty database. It never replaces the working database.
Check sample records, private-data absence, indexes and transactions before any
operator-directed cutover. Backups may contain encrypted MFA seeds, so the separate
MFA key is also required if those enrolled accounts are restored.

Keep a current encrypted erasure journal independently of the selected backup.
If the source is unavailable, the latest independently preserved journal is necessary;
never restore an old snapshot without applying known later deletions. Record backup
cadence, retention, off-site storage, journal export, expiry/deletion, restore owner
and restore objectives in the operator's reviewed policy. No real backup schedule,
public deployment, storage provider or legal retention period is silently selected.

## Monitoring and continuous checks

Probe `/api/health` and `/api/ready` from your deployment monitor. Alert on 503,
repeated server errors, failed/outdated backups and failed notification delivery.
The admin panel shows bounded process counters; these reset on restart and are not
an external uptime or alerting service. Server logs identify slow/failed requests
without including credentials, private answers or query values. Configure durable
log collection in the hosting environment before a pilot.

CI now starts a disposable MongoDB replica set and checks the full company/college
partnership-to-feedback journey, pagination and privacy, demo login setup, MFA,
imports, sharing, erasure, encrypted backup/restore, and all six role screens in a
fresh browser. All fixtures are fictional and all external financial/email/AI providers
are disabled. The browser suite exercises the real rate limits. Signed-in users have separate API
budgets, so a shared company/college network does not consume one small common
allowance. Credential attempts remain IP-limited, with a bounded aggregate limit
for authenticated traffic.

Local equivalents:

```sh
MONGODB_URL='mongodb://127.0.0.1:27037/?replicaSet=interviewspar_demo' \
  .venv/bin/python backend/tests/live_release_check.py

# Once, after npm ci in frontend: npx playwright install chromium
MONGODB_URL='mongodb://127.0.0.1:27037/?replicaSet=interviewspar_demo' \
  .venv/bin/python backend/tests/live_browser_check.py
```

Both checks create and remove only their generated disposable database names.
Production records and the persistent demo workspace are not reset.

Implementation references: [TOTP algorithm](https://www.rfc-editor.org/rfc/rfc6238),
[authenticated encryption](https://cryptography.io/en/latest/fernet/), and
[Playwright CI guidance](https://playwright.dev/docs/ci-intro).
