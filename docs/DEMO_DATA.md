# Simple local client walkthrough

After pulling branch `b3`, run this on **each tester's own PC** using the Python environment that runs the backend:

```sh
python backend/scripts/run_demo.py --client-preview
```

Install backend/frontend dependencies and MongoDB Community first. `mongod --version` should work; Windows users may need to add MongoDB's `bin` folder to PATH. Open the login address printed by the launcher, usually `http://127.0.0.1:5174/login`.

The client preview uses its own reserved `interviewspar_demo_client` database. It keeps the previous `interviewspar_demo` workspace and the normal application database unchanged. Normal application startup does not create sample accounts. Stop with Ctrl+C; restarting the same command preserves your work.

All people, organizations, education, work history and transactions below are **fictional local examples**. No real organization is represented as an IntroSpace customer. Sample meeting links use `example.com`; replace a link before joining a real meeting. Email, reminders, external AI and real payments stay disabled.

## Six simple logins

Password for every account: **`Practice123`** (capital **P**).

| Role | Name | Email | Check |
| --- | --- | --- | --- |
| Admin | Karan Shah | `admin@example.com` | Verify organizations/interviewers; manage test pricing and oversight. |
| Company | Priya Kapoor | `company@example.com` | Nexa Technologies: role → candidates → book → review → decide. |
| College | Neha Patel | `college@example.com` | Riverdale Institute of Technology: partner → screen → refer → track students. |
| Interviewer | Rohan Desai | `interviewer@example.com` | Set availability → accept assignment → interview → submit evaluation. |
| Student | Arjun Mehta | `student@example.com` | Practice/resume/plan; accept the company's invitation; inspect released placement feedback. |
| Candidate | Aditi Shah | `candidate@example.com` | Same practice/resume tools; share availability; view upcoming interview and released feedback. |

Sign out before changing accounts, or use separate browser profiles. There is no account-switch bar. These public passwords belong only in this isolated local sample.

## Explain this hiring story

Nexa Technologies needs a **Junior Backend Developer**. Riverdale is its accepted college partner. Rohan is an approved interviewer with shared availability. Arjun is a college-screened student; Aditi applies directly. The company has one reusable backend evaluation template and an open interviewer work request.

The five interview examples show the useful stages without filling the client view with dispute, refund or correction scenarios:

1. **Arjun: invitation.** Student opens My interviews and accepts the technical interview invitation.
2. **Aditi: choose a time.** Company opens the coding interview waiting for assignment, chooses Rohan and a suggested shared time, and sends the offer. Admin prepares the test quote, the company owner approves it, then Rohan accepts the assignment.
3. **Aditi: upcoming technical interview.** Open the confirmed appointment and calendar. A fresh sample places it in the future.
4. **Aditi: initial screening complete.** Read released feedback and the company's shortlist decision. Private company notes stay hidden.
5. **Arjun: placement screening complete.** College sees the consented feedback and shortlist status; student sees their released feedback.

For a new booking, follow the page's next-step guidance through attendance, evaluation, company review and feedback release. Company-provided meeting links are used for the first release. A test quotation or ledger entry never moves money.

Students and direct candidates share personal practice, coding, preparation, resume and report features. Arjun also has comparable SQL/behavioral practice attempts, a saved coding answer (explicitly ungraded), a resumable coding session, a preparation checklist and resume/job-description assessments. New code execution needs the configured isolated runner; `--without-runner` checks the unavailable-runner guidance.

The sample files are in `backend/.demo/client_files/`:

- `Arjun_Mehta_Resume.docx` and `Aditi_Shah_Resume.docx` — real uploadable resumes with Python/FastAPI, SQL and React project evidence.
- `Backend_Developer_Job_Description.txt` — paste into job-description preparation.
- `Candidate_Invitations.csv` — two readable example invitees, Meera Joshi and Dev Patel.
- `accounts.json` — role identities and single-use recovery links.

## Existing local test work

Running without `--client-preview` continues to use your existing reserved demo database. An additive upgrade changes only exact, unchanged seed labels (including names in membership, job, quotation and booking snapshots). It preserves IDs, user-created records, edited values, agreed booking dates, statuses, evidence, passwords and history. Existing complex interviews are kept; use the separate client preview for the small story.

If a tester changed a sample password, stop the launcher and run:

```sh
python backend/scripts/run_demo.py --client-preview --refresh-logins
```

This restores the simple passwords and verification for the six main accounts, revokes old sessions, and preserves work. Sign in again afterward.

Fresh samples schedule availability and appointments relative to creation time. Restarting preserves agreed dates. To deliberately discard **only this client sample's** edits and renew dates/links:

```sh
python backend/scripts/run_demo.py --client-preview --reset-data
```

Reset is explicit and guarded: only a reserved, seed-owned database can be reset; unmarked populated databases are refused. The normal `.env` is never rewritten. `DEMO_MONGODB_URL` and `DEMO_DATABASE` can select another reserved testing workspace when `--client-preview` is omitted. The local replica set uses port 27037 and persistent files under `backend/.demo/mongo/`.

## Optional QA examples

The supporting accounts `viewer@example.com` (Vikram Rao), `pending@example.com` (Sneha Iyer) and `unverified@example.com` (Rahul Verma) use the same password. They check read-only access, pending interviewer approval and verification restrictions. Recovery links printed by the launcher affect only the unverified account and expire after 24 hours.

Disposable acceptance tests request `include_edge_cases=True` to cover private evaluations, correction requests, open disputes, cancellations and simulated refunds. For a separate manual QA workspace, choose a new reserved name and use `--include-edge-cases`. That option never converts an existing workspace or resets it automatically.
