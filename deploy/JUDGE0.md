# Live coding runner

If samples say execution is not configured, the backend has no isolated runner
URL. Installing the editor packages does not provide an execution service.
Code stays saved and correctness stays unscored until a real runner is connected.

Configure the runner on the machine hosting FastAPI. A local runner on one
computer does not automatically connect a Windows or deployed backend elsewhere.
That backend needs its own reachable private/HTTPS runner URL and server-side
authentication settings, followed by an API restart. Never put these credentials
in frontend environment variables or commit `backend/.env`.

InterviewSpar sends JavaScript and Python submissions to a configured Judge0
instance. Run the service on a dedicated Linux host or isolated VM. Start with
the official [Judge0 CE release and deployment instructions](https://github.com/judge0/judge0/releases/tag/v1.13.1).

1. Configure the runner with distinct PostgreSQL and Redis passwords and an
   authentication token using `X-Auth-Token`.
   Keep execution networking disabled and restrict access to the runner to the
   application backend.
2. Set `JUDGE0_API_URL` in the backend environment to the Judge0 base URL and
   `JUDGE0_API_KEY` to the runner token. A runner on the same machine can use a
   loopback URL. Use the private service address or HTTPS for a remote runner.
3. Restart the API after configuring its environment. Verify both languages
   before testing interview submissions. From `backend`, with the Python
   environment activated:

```sh
python scripts/check_code_runner.py
# Optional synthetic CPU-limit test, still executed only by the runner:
python scripts/check_code_runner.py --check-limits
```

The verifier checks correct and wrong synthetic answers in Python and JavaScript.
It never runs submitted programs on the API host. A URL being configured does not
establish live runner health: the verifier must pass against the chosen service.

For the complete sample/submission/report check, use a local disposable test
MongoDB URL and the configured runner:

```sh
MONGODB_URL='mongodb://127.0.0.1:27017/?replicaSet=rs0' python tests/live_code_runner_check.py
```

This creates and removes its own test database, runs the missing-coverage exercise
in both languages, verifies wrong outputs, and checks hidden results in the saved
report. It sends no real email and disables AI review. To try the same isolated
flow in the participant preview, `PREVIEW_CODE_RUNNER=true` enables only a
configured loopback runner; preview execution remains off by default.

## Existing local development VM

The existing dedicated `judge0` VM has been restored using cached Judge0 1.13.1
images. Its disk was expanded to 30 GiB, preserving the cached data; execution uses
cgroups v1 and a token-protected loopback-only listener. The default Docker profile
was not changed. Local backend credentials are in ignored `backend/.env`; new
deployments need their own configuration. Keep the runner VM running while
practicing. If this already configured VM is stopped, resume it with:

```sh
LIMA_HOME="$HOME/.colima/_lima" limactl start --tty=false colima-judge0
LIMA_HOME="$HOME/.colima/_lima" limactl shell --workdir=/tmp colima-judge0 -- sudo docker compose -p interspar-judge0 -f /opt/interviewspar-judge0/compose.yml up -d
```

Use these existing-profile commands rather than regenerating its networking with
`colima start`; its persistent Lima port-forwarding rules were narrowed to
loopback. Startup environment dumps and container logging were disabled before
the final credential rotation. Do not print runner configuration or raw startup
environments when diagnosing it. The local emulated VM uses 30s case/90s run
connection budgets; the program CPU 2s/wall 5s/memory/network limits remain intact.

Real checks passed through the API and browser: both languages 2/2 public samples,
wrong-answer detection, and submission/report 2/2 samples + 3/3 hidden cases. Old
saved attempts that were never executed stay unscored; **Retry this question**
creates a new attempt with the connected runner.
Both languages also correctly reject a synthetic infinite loop with an observed
Time Limit Exceeded result, rather than an infrastructure failure.

The adapter uses asynchronous submission tokens with bounded polling, following
the [Judge0 API protocol](https://ce.judge0.com/#submissions-submission-post).
Hosts do not need `wait=true` support. Queue delays, credential failures and
provider outages leave correctness unscored. Public sample diagnostics remain
bounded; hidden-case inputs and diagnostics are not returned.

## Hosted gateway authentication

If you choose a Judge0 service through RapidAPI, copy the service's **base URL**
and hostname from its dashboard, then set backend-only values:

```dotenv
JUDGE0_API_URL=https://your-selected-runner-host
JUDGE0_API_KEY=your-private-key
JUDGE0_AUTH_HEADER=X-RapidAPI-Key
JUDGE0_API_HOST=your-selected-runner-host
```

Use the exact values supplied by that service, without `/submissions` or query
parameters in the base URL. No provider account or plan is selected automatically.
The two gateway headers follow [RapidAPI's authentication documentation](https://docs.rapidapi.com/docs/configuring-api-security).
For self-hosted Judge0 retain `JUDGE0_AUTH_HEADER=X-Auth-Token` and leave
`JUDGE0_API_HOST` blank. Credentials belong only in backend deployment secrets,
never frontend `VITE_` variables. Redirects are rejected so credentials and source
cannot be forwarded to another endpoint; configure the final service base URL.

## Troubleshooting

- **Not configured:** set the base URL for a provisioned isolated service.
- **Configuration invalid:** use HTTP/HTTPS, no embedded login/query/fragment,
  and valid authentication headers. Use HTTPS remotely or a trusted private/loopback address.
- **Credentials rejected:** check the API key, header name and gateway hostname.
- **Busy or timed out:** check the runner's workers, queue and service capacity.
- **JavaScript or Python verifier failure:** confirm language IDs 63 and 71
  are available on that Judge0 instance.

Slow development VMs can increase provider/queue budgets without increasing
the submitted program's 2-second CPU or 5-second wall-time limits:

```dotenv
# Optional; defaults are 12 seconds per case and 30 seconds per run.
JUDGE0_CASE_TIMEOUT_SECONDS=30
JUDGE0_RUN_TIMEOUT_SECONDS=90
```

Use positive finite values, with case no greater than run. Maximum budgets are
60 seconds per case and 120 seconds per run. Polling stops at the applicable
deadline or its attempt cap; late results remain unscored. Keep the defaults
unless the chosen runner's measured queue/virtualization overhead needs more
time. Restart the API after changing these backend settings.

The editor displays expected and returned values for public samples and bounded
compile or runtime diagnostics when provided. Hidden cases remain server-side
and are reported as counts.
