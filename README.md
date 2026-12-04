# InterviewSpar

Interview practice with saved rounds, resume evidence analysis, optional AI feedback,
and an experimental coaching classifier. The supported application is **React +
Vite → FastAPI `/api` → MongoDB**. Older Express and interview-v2 implementations
are retained for reference but are not part of the default application.

For hosting the complete app from branch `b3`, see the [Vercel deployment guide](docs/VERCEL.md).

## Run locally

Prerequisites: Python 3.13, Node.js 22.12+ (or 24), and an accessible MongoDB database.
The current test run used Python 3.13. Do not point tests at a personal or production database.

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
```

Edit `backend/.env` locally: set `MONGODB_URL`, `MONGODB_DATABASE`, and a random
`JWT_SECRET` (at least 32 random bytes). Never commit this file. MongoDB must be
running; startup checks connectivity and creates indexes.

```sh
cd backend
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. Vite forwards `/api` unchanged to port 8000.
Health: `http://127.0.0.1:8000/api/health`. Interactive API reference:
`http://127.0.0.1:8000/docs`. Backend `npm run dev` is also an alias for Uvicorn
when the virtual environment is activated; Node dependencies are not required for FastAPI.

## Current journey

1. Sign up, sign in, and edit your profile. Password changes and logout revoke old tokens.
2. Optionally upload a text PDF or DOCX with storage consent. Resume Intelligence
   shows extracted evidence, role findings, job-description coverage, and recommendations.
   Compare the required skills evidenced across available roles and open **Practice
   this gap** to preselect a supported practice topic.
3. Choose Coding, Technical, or HR practice. **Practice coding** starts a
   coding-only session with two domain exercises for student/junior levels or three
   for other levels. Technical setup can add coding before spoken questions or
   run a short session on one skill. Preview the camera and check microphone
   access for spoken sessions before joining.
   Saving the interview requires consent. External AI feedback is optional.
4. Complete your selected rounds in one call. Join with speech consent. For each
   spoken prompt, hear the question and answer aloud. Select **Review
   transcript** to finish recording. Check the read-only captions, then send the
   answer or record again. Progress and observations persist.
5. Resume interviews or open reports from the dashboard. Reports surface a strength
   and one priority when supported by the answers. **Practice this again** opens
   setup with the relevant topic or coding track. Print a
   compact PDF, or opt in to the full transcripts and delivery details before
   printing. You can delete an interview from its report.

The coding editor supports JavaScript and Python. **Run samples** runs the
examples shown with the prompt. **Submit solution** grades the samples and hidden
tests using isolated Judge0. Set `JUDGE0_API_URL` for execution and, if required,
`JUDGE0_API_KEY`. With execution unavailable, the app saves submitted code and
leaves correctness unscored. See the [live runner setup](deploy/JUDGE0.md). Optional Groq code review gives feedback on edge
cases, complexity, and improvements. Test results determine correctness.
The editor restores code and language after a reload in the same browser tab.
Drafts clear on submission, completion, or sign-out.

Question selection prefers unseen prompts across recent sessions in the same
domain and track. It revisits weaker skills when isolated test results support
that choice and adjusts the order of remaining coding exercises using graded
results. Spoken practice with AI consent can add one contextual follow-up.

The microphone pauses while candidates code. The consented camera stays connected
and samples face presence locally. The report shows camera and tab visibility
observations separately from code scores.

## Configuration

| Variable | Purpose |
| --- | --- |
| `MONGODB_URL` | Required connection URI; keep credentials private |
| `MONGODB_DATABASE` | Database name, default `interspars` |
| `JWT_SECRET` | Required random signing secret |
| `CLIENT_ORIGIN` | Comma-separated allowed browser origins |
| `GROQ_API_KEY`, `GROQ_MODEL` | Optional evaluation for opted-in sessions. Defaults to `openai/gpt-oss-20b` when a key is set. |
| `JUDGE0_API_URL`, `JUDGE0_API_KEY` | Optional isolated execution service and `X-Auth-Token` |
| `JUDGE0_AUTH_HEADER`, `JUDGE0_API_HOST` | Optional provider authentication header (default `X-Auth-Token`) and gateway hostname; backend-only |
| `API_PROXY_TARGET` | Optional Vite development proxy override |

## Recruitment pilot

To try every supported module with fictional people, reports, a resume, preparation
plan, recruitment assignments and test finances, start the separate persistent demo:

```sh
python backend/scripts/run_demo.py --client-preview
```

Use the existing backend Python environment. The launcher creates its own local
client sample database with one connected hiring story. Sign out to change roles. All sample accounts use
`Practice123`; use `student@example.com`, `company@example.com`,
`interviewer@example.com`, `candidate@example.com`, `college@example.com`, or
`admin@example.com`. Each tester must run this demo command on their own PC to
create its local accounts. These accounts are never created by normal application startup.
Stop with Ctrl+C and resume later with the same command. Add `--reset-data` to
restore only the selected marked sample workspace. The existing demo database is preserved. See the [short module checklist](docs/DEMO_DATA.md).

Sign-in opens your relevant workspace: **Hiring**, **Placements**, **Interviewer
work**, **My interviews**, or **Administration**, according to current access.
Students and candidates share a dashboard with practice and recruitment interviews.
Approved companies and colleges connect through **Partners & interview requests**;
companies publish student count, offered pay and evaluation criteria under **Find interviewers**.
Verified professionals apply; the company owner accepts an application to allocate the batch.
Candidate appointments then use that awarded interviewer and locked evaluation brief. Colleges can
search all students and open their complete consented interview history.
The Account menu provides
**Workspace setup** for new organizations/interviewer applications and optional
**Personal practice** for people using a work account. Shared account settings
keep identity, security, appearance and privacy together.

Recruitment writes require MongoDB Atlas or a replica set. A trusted operator
grants the first administrator; no default admin account exists. Companies supply
meeting links. All quotations, collections, refunds and payouts are explicitly
simulated; real money movement is disabled. Pricing and commissions are entered
by authorized administrators, initially in INR.

Read the [complete plan and stakeholder flows](docs/RECRUITMENT_PLAN.md) and
[configuration, participant guide and operating limits](docs/RECRUITMENT_OPERATIONS.md)
before enabling the pilot for real candidates.

Voice mode defaults to browser text-to-speech; online Edge TTS is optional and
falls back to the browser when unavailable. Browser dictation may use the browser
vendor's speech service. Use Chrome or Edge with microphone permission on localhost
or HTTPS. Voice mode must be joined again after a reload; capture never resumes
without a new user action.

Delivery reports show transcript fillers, microphone-based speech/pauses and pace,
local face presence/framing, tab visibility, and automatic speech-flow, confidence,
and attention cues. There is no confidence self-rating or written-answer option.
Confidence describes vocal steadiness; attention combines camera presence and tab
visibility. These are documented practice heuristics, not validated psychological
measurements. Unavailable observations stay null.
Camera frames and raw microphone audio are never stored or uploaded by InterviewSpar.
The face model loads locally only when the camera is enabled. See
[the delivery feature guide](docs/VOICE_VIDEO_INTERVIEW.md) for definitions and limits.

For request alerts, CSV previews, sharing controls, ownership handover, two-step
sign-in, readiness, encrypted backups and reviewed deletion, see the
[release and operator guide](docs/RELEASE_OPERATIONS.md). The UI now uses light
neutral surfaces, distinct practice colors and locally hosted editorial typography.

## Guided first interview

Open `/demo` or choose **Try the guided demo** from Home or the practice chooser.
The public walkthrough covers one question, transcript review, and feedback.
Use the example answer without devices, or try a spoken answer with an optional
camera preview. An optional silent camera clip can be recorded for up to two
minutes and replayed locally to review framing. Clips are cleared on restart or
when leaving the page. Only recognized text and numeric observations are sent
for stateless feedback. The demo does not create an interview-history entry.

Recognized spoken drafts in saved interviews now recover after refresh in the
same browser tab. Rejoin to review the transcript before sending or recording
again. Earlier audio/camera measurements cannot be recovered, so restored
transcripts have incomplete speech coverage. Confirmed submission, completion,
deletion, or logout clears the draft.

Role presets now select from 55 curated scenarios across 11 roles.
Explicit topic practice and exact-question retries retain their selected content.

## Interview length and finish controls

Choose Coding, Technical, or HR practice, then a 10, 15, or 30-minute target.
New website sessions default to 15 minutes with a shorter question set.
The countdown begins when you join. It pauses while disconnected or confirming
completion and offers five more minutes when the target is reached.

The sticky **End interview** control opens a confirmation. Students can save
their current answer before finishing or open feedback for already submitted
answers. Technical role presets use the curated role scenarios. HR practice and coding use the existing behavioral questions and domain exercises. New role requests
are stored in MongoDB's `role_requests` collection with `status: "new"`.

## Preparation and email delivery

Open **Preparation** to paste a job description, choose practice topics, preview
questions, and save an editable schedule. The pasted description is processed
in memory. The saved schedule stores the selected topics and sessions.
Reports show answer guidance and accept question, test case, or feedback flags.
Review pending flags in the MongoDB `question_flags` collection using
`status: "new"` and the saved session and question IDs.

Configure `PUBLIC_APP_URL` and the `SMTP_*` settings in
[backend/.env.example](backend/.env.example) for password reset, verification,
and opt-in practice reminders. Use the public frontend origin so email links
reach the correct deployment. SMTP uses STARTTLS by default. Set
`SMTP_IMPLICIT_TLS=true` for implicit TLS. The backend checks reminders every
minute while running. Verified users choose days and a local time. Reminders
are attempted once per scheduled day through the interview date.

Run `python tests/feedback_benchmark.py` from `backend` to compare curated
spoken answers and execute trusted Python solutions against the exercise
tests. Add `--ai` to check configured AI grading or `--judge0` to compare
the deployed runner against the local results. These small fixtures check
regressions in feedback and grading.

## Checks

```sh
source .venv/bin/activate
cd backend
python -m unittest discover -s tests -q
cd ..
python -m unittest discover -s ml -p 'test_*.py' -q
cd frontend
npm test
npm run build
npm run lint
```

Backend HTTP tests use synthetic in-memory collections and mocked providers.
They do not establish live MongoDB, Groq, Judge0, or browser acceptance.
See [TODO.md](TODO.md) for the exact verification record and outstanding tasks.
The separate [site verification report](docs/SITE_TEST_REPORT.md) documents live
database and Chrome checks, their opt-in commands, confirmed fixes and remaining limits.

## Project reference

- [Architecture and source map](architecture.md): folders, important files, database, execution flows, and risks.
- [Follow-up quality review](docs/QUALITY_REVIEW.md): confirmed bugs, accuracy corrections, and test results.
- [API contract](docs/API.md): supported endpoints, payloads, errors, and lifecycle.
- [Deployment](docs/DEPLOYMENT.md): container build, reverse proxy, storage, and service requirements.
- [ML guide](ml/README.md): features, training, evaluation, and limitations.
- [Resume intelligence design and implementation record](docs/RESUME_INTELLIGENCE_IMPLEMENTATION_PLAN.md).

The classifier was trained mostly on synthetic examples and is not validated for
hiring decisions. Seed role rubrics are provisional; unavailable scores stay null.
Live payments, managed video/socket rooms, automated anti-cheat, and certificate
issuance are not enabled. Recruitment uses manual professional verification,
domain-matched assignments and test financial records.
