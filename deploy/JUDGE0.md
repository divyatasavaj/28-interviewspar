# Live coding runner

If samples say execution is not configured, the backend has no isolated runner
URL. Installing the editor packages does not provide an execution service.
Code stays saved and correctness stays unscored until a real runner is connected.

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

The editor displays expected and returned values for public samples and bounded
compile or runtime diagnostics when provided. Hidden cases remain server-side
and are reported as counts.
