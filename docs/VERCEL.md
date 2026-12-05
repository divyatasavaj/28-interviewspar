# Vercel deployment

Current test release: [IntroSpace](https://introspace-eta.vercel.app), published
to the owner's `introspace` project. The frontend and API are online, using a
separate production database. Local sample accounts were not copied. Deployment
currently uses the signed-in CLI; automatic Git deployment is not connected.
Email delivery, an online isolated code runner and a frequent scheduler still
require operator configuration. Payments remain disabled.

Role entry points share one registration screen:
[Company](https://introspace-eta.vercel.app/signup?workspace=company),
[College](https://introspace-eta.vercel.app/signup?workspace=college), and
[Interviewer](https://introspace-eta.vercel.app/signup?workspace=interviewer).
Company/college registration submits a pending organization application directly
to platform review; it does not activate hiring or bypass identity and access
checks. The account's saved intent resumes unfinished setup or its review receipt.

Deploy branch **`b3`** from the **repository root**, using the checked-in
`vercel.json`. This uses [Vercel Services](https://vercel.com/docs/services)
(currently Beta) to ship the existing frontend and API together in one project.
Set the Git integration's Production Branch to `b3` when enabling automatic releases.

## Services and routing

- `frontend`: Vite in `frontend/`; installs with `npm ci`, builds `dist` with
  `VITE_DEMO_MODE=false VITE_RESUME_MAX_MB=4 npm run build`.
- `backend`: FastAPI from the repository root, entrypoint `vercel_app:app`.
  Root `requirements.txt` mirrors the backend dependencies as a flat manifest; keep
  it aligned with `backend/requirements.txt`. `.python-version`
  selects Python 3.13. Keeping this service at the root preserves the shared `ml/` package.
  FastAPI is pinned to the locally verified version; newer native telemetry currently
  conflicts with the host's OpenTelemetry logger interface.
- `/api/*` goes to FastAPI with its prefix intact. Other paths go to the frontend;
  its SPA fallback supports direct links and refreshes on account/interview pages.

Do not change the Vercel project Root Directory to `frontend`: that omits the API.
No separate public API URL is needed; the browser calls same-origin `/api`.

## Required private configuration

Add these backend settings to the appropriate Vercel Preview/Production environments,
then redeploy. Keep preview data separate from production data.

| Setting | Value to supply |
| --- | --- |
| `MONGODB_URL` | Reachable remote MongoDB URI; Atlas or a replica set is required for recruitment transactions. Configure its credentials and network access for the deployment. |
| `MONGODB_DATABASE` | Dedicated database name. |
| `JWT_SECRET` | A stable, strong random signing secret; use at least 32 random bytes. |
| `MFA_ENCRYPTION_KEY` | A valid Fernet key, generated once and kept stable so existing authenticator seeds remain readable. |
| `CLIENT_ORIGIN`, `PUBLIC_APP_URL` | Public HTTPS site origin when using a custom domain; otherwise the adapter supplies the Vercel deployment origin. |

Generate a Fernet key privately with
`python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'`.
Store it in the secret manager, not the repository. Never prefix backend secrets
with `VITE_`; Vite variables are public browser configuration.

`vercel_app.py` defaults to `APP_ENV=production`, `ADMIN_MFA_REQUIRED=true`,
`BACKGROUND_JOBS_ENABLED=false`, and `RESUME_MAX_FILE_BYTES=4194304` (4 MiB).
It forces `APP_DEMO_MODE=false`; sample users are not created by deployment.
Do not override these production safeguards with local/demo values.
Normal local startup keeps the existing 10 MiB resume limit. Vercel's frontend
and backend both use 4 MiB, leaving space for multipart metadata within the host's
request limit. Keep both limits aligned when changing hosts.

Provision the first administrator using the trusted operator procedure in
[recruitment operations](RECRUITMENT_OPERATIONS.md), then complete two-step setup.
No shared/default administrator credentials are provisioned.

## Email and scheduled work

Set `SMTP_*` and the correct `PUBLIC_APP_URL` for password recovery, verification,
invitations and reminder delivery. Optional Groq and isolated Judge0 settings are
documented in [backend/.env.example](../backend/.env.example).
Without Judge0, code can be saved, but samples cannot execute or establish correctness.

Persistent reminder/notification workers are disabled on Vercel. **No schedule is
enabled by this configuration.** To process queued notifications, due preparation
reminders and erasure reconciliation, configure an external scheduler to call
`GET /api/internal/scheduled-jobs` with `Authorization: Bearer <CRON_SECRET>`.
Set a private `CRON_SECRET` distinct from `JWT_SECRET`; without it, the endpoint
returns 503 and performs no work. Missing/incorrect authorization returns 401.
Precise reminders require a frequent scheduler, for example every minute, plus
working SMTP. A daily schedule cannot provide the selected reminder time.
Monitor the bounded maintenance batches and delivery results as usage grows.

## Verify a deployment

1. Confirm `/api/health` returns JSON and `/api/ready` returns 200 with
   `{"status":"ready"}`. A 503 readiness result needs database/security configuration
   corrected; a built frontend alone does not prove the API is ready.
2. Open and refresh `/login`, `/account`, and an interview deep link. Check fonts,
   model assets, sign-in, logout, and ownership across two separate test accounts.
3. Upload a consented PDF/DOCX below 4 MiB; verify larger files are rejected before
   upload. Complete practice and, with a configured runner, run coding samples.
4. Verify a company/interviewer/candidate booking and released feedback using
   dedicated test records. Check email delivery and authenticated maintenance
   separately when those optional services are enabled.

All recruitment collections, refunds, commissions and payouts remain **test-only**.
Deployment does not enable real charges or money transfers. Existing provider,
business-policy and compliance launch gates still apply.
