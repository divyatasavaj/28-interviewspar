# Try every module with demo data

From the project folder, run:

```sh
python backend/scripts/run_demo.py
```

**Each tester must run this on their own PC after pulling branch `b3`.** Pulling
GitHub code does not copy another person's database or accounts. This command
creates the local demo accounts and starts both services. Open the login address
it prints (usually `http://127.0.0.1:5174/login`); the page has a **DEMO** banner.
Use the installed backend Python environment and frontend dependencies. This
local demo also needs the MongoDB Community server: `mongod --version` should
work in the terminal. On Windows, add MongoDB's installed `bin` folder to PATH
and reopen the terminal if that command is missing.

Use the Python environment that already runs the backend. The launcher prints the
web address, account list, and sample-file locations. It uses a separate,
persistent `interviewspar_demo` database and local-only servers. Your normal
application database and settings are not replaced. Stopping the launcher keeps
your demo changes for next time.
The **Demo workspace** bar lets you switch roles with one click. Each demo tab
keeps its own login, so you can compare the company, candidate and interviewer
journeys side by side. Reloading keeps that tab signed in; closing it ends that
tab's login. Switching clears only that tab's unsent drafts. Signing out also
revokes other sessions belonging to that same account.
An existing configured local code runner is used automatically; `--without-runner` lets you
check the unavailable-runner guidance instead.

Normal sign-in now opens the relevant workspace. Student and candidate accounts
share practice, preparation, resume, reports and their recruitment invitations;
company, college, interviewer and admin accounts see their own work menus.
Users with overlapping responsibilities keep all relevant work sections.
The Account menu keeps **Personal practice**, **Workspace setup**, preferences,
and privacy requests available without filling the main menu with unrelated tools.
Company/team settings and approved interviewer profile/availability are secondary
disclosures. Old interview setup and report links still work; inactive public
pricing/subscription URLs return to Home because there is no live subscription checkout.

All accounts use **`Practice123`** (capital **P**). These public test credentials belong only in
the isolated local demo; do not create these accounts in a public deployment.

| Login | What to open and check |
| --- | --- |
| `student@example.com` | Dashboard, practice history, resume, preparation plan, saved questions, and skill progress. |
| `company@example.com` | Hiring: openings, templates, candidates, suggested times, review, decisions, and test quotations. |
| `candidate@example.com` | My interviews: pending invitations, confirmed schedule, and company-released feedback. |
| `interviewer@example.com` | Interviewer work: approved profile, offers, evaluations, quality reviews, and simulated earnings. |
| `college@example.com` | Placements: student consent, screening, referral, and limited placement progress. |
| `admin@example.com` | Administration: verification, test pricing, disputes, audit, and quality. Also open Data & privacy to review the private request queue. |
| `pending@example.com` | Interviewer work: pending verification and the next-step guidance. |
| `viewer@example.com` | Hiring: read-only team access. Editing and financial actions should stay unavailable. |
| `unverified@example.com` | Email-verification guidance should block protected actions. |

The demo now also includes a fictional accepted company–college connection,
accepted interview requests for the sample hiring roles, and an open interviewer
work request. Open company/college **Partners & interview requests** to check both
sides, company **Recruit interviewers** to review applicants, interviewer **Find
interview work** to apply, and college **Students & progress** for roster status
and each student's interview history. Existing demo data receives these examples
once on the next demo start; edited or ended relationships are not reset.

Existing demo installations receive these simpler logins on the next demo start,
while keeping their saved practice and recruitment records. If someone later
changes a test password, stop the demo and restore its advertised logins with:

```sh
python backend/scripts/run_demo.py --refresh-logins
```

This repairs demo logins without deleting test work. Other tabs using an old
session must sign in again. The six main roles become email-verified for testing;
supporting accounts keep their existing verification status.

Check these flows in order:

1. **Student:** open a completed report, expand an answer, read its guidance,
   save a question, and choose **Retry this question**. Resume the active coding
   attempt from the dashboard.
2. **Resume and job description:** view the synthetic resume and stored
   comparison, then use the sample job-description file to create or edit a
   preparation plan. Mark one task complete and check it stays saved.
3. **Company:** open the waiting candidate, choose an approved interviewer, find
   a shared slot, and save a proposal. Reuse a role template and confirm its fields
   remain editable.
4. **Interviewer:** inspect an offer, then open a completed assignment to view
   evidence, quality feedback, and test earnings.
5. **Candidate:** compare released and unreleased interviews. Internal hiring
   notes and private interviewer quality reviews must stay hidden.
6. **College:** review a consented student and placement progress. Private meeting
   links and internal notes must stay hidden.
7. **Admin:** inspect the pending interviewer, resolve a demo dispute, and review
   a private data request. A request does not automatically delete account data.
8. **Access checks:** sign in as the read-only teammate and unverified account.
   Confirm each gets useful guidance instead of permission to manage interviews.
9. **Account recovery:** use the printed demo verification and reset links. They
   affect the unverified demo account only. Resetting the data restores its
   original password and unverified state.

The saved practice history is **synthetic demonstration data**, not proof that AI,
camera analysis, or a code runner evaluated a real student. New sample runs need
the configured isolated runner. Email and practice reminders stay off, company
meeting links are fictional, and financial records never move real money.

To restore the original demo data:

```sh
python backend/scripts/run_demo.py --reset-data
```

Reset affects only the reserved demo database. It removes edits made while
testing those demo accounts. Keep your real work in the normal application.

The sample resume, job description, candidate CSV and account-link file are in
`backend/.demo/files/`. The launcher prints demo verification/reset links for the
unverified account, so their single-use flow can be tried without sending mail.
These demo links last 24 hours; normal password-reset emails keep their existing
shorter lifetime. Reset refreshes dates and expiring examples. `DEMO_MONGODB_URL` and `DEMO_DATABASE`
may select a different dedicated demo connection/name; ordinary database names
are rejected. The default local replica set uses port 27037 and persistent files
under `backend/.demo/mongo/`. The normal application's `.env` is not edited.

Verification passed: 337 backend tests, 110 frontend tests, 34 real database flow
checks plus the database-name guard and production build. The demo helper and
credentials are excluded from the normal production frontend build. Browser
checks confirmed all six new role credentials, one-click role switching,
populated student/preparation/company/admin screens and candidate privacy
boundaries. Seeded code history stays explicitly ungraded; fresh
attempts can use the already configured local isolated runner.
Stopping/restarting the actual launcher also preserved the account IDs, practice
history and working login during verification.
Reset also renews the sample dates and links if an old demo no longer has future
availability or its verification link has expired.

Public pages and the guided demo do not need saved seed records; open them from
the normal navigation. New live coding checks still use the separate isolated
runner, and device checks still use your browser's own permissions.
