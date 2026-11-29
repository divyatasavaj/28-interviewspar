"""Run submissions only in a configured isolated Judge0 service, never on this host."""

from __future__ import annotations
import base64
import json
import math
import os
import re
from time import monotonic, sleep
from urllib.error import URLError, HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

LANGUAGES = {"javascript": 63, "python": 71}
POLL_ATTEMPTS = 40
POLL_INTERVAL = 0.25
EXECUTION_TIMEOUT = 30
CASE_TIMEOUT = 12


class NoProviderRedirect(HTTPRedirectHandler):
    """Never forward runner credentials or submitted source to another URL."""
    def redirect_request(self, request, fp, code, message, headers, newurl):
        return None


# Kept as a module-level callable so protocol tests can replace all network I/O.
urlopen = build_opener(NoProviderRedirect()).open


def strict_json(text):
    """Accept bounded, finite JSON that can safely be returned by the API."""

    def reject_constant(value):
        raise ValueError("Non-finite JSON value")

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Non-finite JSON number")
        return number

    value = json.loads(text, parse_constant=reject_constant, parse_float=finite_float)
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if depth > 50:
            raise ValueError("JSON nesting limit exceeded")
        if isinstance(item, dict):
            pending.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, list):
            pending.extend((child, depth + 1) for child in item)
    json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf8")
    return value


def same_json_value(actual, expected):
    """Compare JSON values without treating booleans as numbers."""
    if isinstance(actual, bool) or isinstance(expected, bool):
        return type(actual) is type(expected) and actual == expected
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(same_json_value(a, e) for a, e in zip(actual, expected))
        )
    if isinstance(expected, dict):
        return (
            isinstance(actual, dict)
            and actual.keys() == expected.keys()
            and all(
                same_json_value(actual[key], value) for key, value in expected.items()
            )
        )
    return actual == expected


def _runner_settings():
    endpoint = os.getenv("JUDGE0_API_URL", "").strip().rstrip("/")
    if not endpoint:
        return None
    try:
        parsed = urlsplit(endpoint)
        if (parsed.scheme not in {"https", "http"} or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment
                or "\\" in endpoint or "\x7f" in endpoint
                or any(character.isspace() or ord(character) < 32 for character in endpoint)):
            raise ValueError("Invalid runner base URL")
        parsed.port  # Reject malformed/out-of-range ports without disclosing it.
    except ValueError:
        raise ValueError("Configure a valid runner base URL without embedded credentials, query parameters or fragments.") from None
    auth_header = os.getenv("JUDGE0_AUTH_HEADER", "X-Auth-Token").strip()
    api_key = os.getenv("JUDGE0_API_KEY", "").strip()
    host = os.getenv("JUDGE0_API_HOST", "").strip()
    if (not re.fullmatch(r"[!#$%&'*+.^_`|~A-Za-z0-9-]{1,100}", auth_header)
            or auth_header.lower() in {"host", "content-type", "content-length", "connection"}
            or len(api_key) > 4096 or not api_key.isascii()
            or any(ord(character) < 32 or ord(character) == 127 for character in api_key)):
        raise ValueError("Configure a valid runner authentication header and server-side API key.")
    if host and (len(host) > 253 or not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                                         for label in host.split("."))):
        raise ValueError("Configure the gateway host as a hostname without a scheme or path.")
    if auth_header.lower() == "x-rapidapi-key" and (not api_key or not host):
        raise ValueError("Configure both the hosted runner API key and gateway host.")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers[auth_header] = api_key
    if host:
        headers["X-RapidAPI-Host"] = host
    return endpoint, headers


def runner_configuration():
    """Public configuration state only; never exposes a URL, key or host.

    Valid settings do not establish a healthy or reachable execution provider.
    The operator's synthetic check verifies that separately.
    """
    try:
        settings = _runner_settings()
    except ValueError as error:
        return {"configured": False, "status": "misconfigured", "message": str(error)}
    if settings is None:
        return {"configured": False, "status": "unconfigured",
                "message": "Code execution is not configured. Ask the platform administrator to connect an isolated runner; your code can still be saved for review."}
    return {"configured": True, "status": "configured",
            "message": "An isolated code runner is configured. Availability is checked when samples run."}


def execution_endpoint():
    try:
        settings = _runner_settings()
        return settings[0] if settings else ""
    except ValueError:
        return ""


def _provider_json(url, headers, deadline, body=None):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError("Execution deadline exceeded")
    request = Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    with urlopen(request, timeout=min(8, remaining)) as response:
        raw = response.read(131073)
    if len(raw) > 131072:
        raise ValueError("Provider response too large")
    result = strict_json(raw)
    if not isinstance(result, dict):
        raise ValueError("Invalid provider response")
    return result


def _completed(result):
    status = result.get("status")
    if status is None and result.get("token"):
        return False
    if not isinstance(status, dict) or type(status.get("id")) is not int:
        raise ValueError("Invalid provider status")
    if status["id"] in {1, 2}:
        return False
    if status["id"] not in range(3, 13):
        raise ValueError("Provider did not evaluate the submission")
    return True


def _submission_result(endpoint, headers, body, deadline):
    # Token polling works with hosts that disable wait=true and avoids requiring
    # their HTTP request to remain open for compilation and code execution.
    result = _provider_json(endpoint + "/submissions?base64_encoded=true&wait=false", headers, deadline, body)
    if _completed(result):
        return result
    token = result.get("token")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", token):
        raise ValueError("Invalid provider submission token")
    for _ in range(POLL_ATTEMPTS):
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError("Execution deadline exceeded")
        sleep(min(POLL_INTERVAL, remaining))
        result = _provider_json(endpoint + "/submissions/" + token + "?base64_encoded=true", headers, deadline)
        if _completed(result):
            return result
    raise TimeoutError("Provider did not finish within the polling limit")


def execute_cases(code, language, cases, function_name="solve", *, include_diagnostics=False):
    configuration = runner_configuration()
    unavailable = {
        "status": "unavailable",
        "passed": 0,
        "total": len(cases),
        "results": [],
        "message": "Code execution is not configured. Your code can still be saved for review.",
        "reason": "not_configured",
    }
    if not configuration["configured"]:
        return {**unavailable, "message": configuration["message"],
                "reason": "configuration_invalid" if configuration["status"] == "misconfigured" else "not_configured"}
    endpoint, headers = _runner_settings()
    if language not in LANGUAGES or not re.fullmatch(
        r"[A-Za-z_][A-Za-z0-9_]*", function_name
    ):
        return {
            **unavailable,
            "status": "invalid",
            "message": "Unsupported language or function signature.",
        }
    if not cases or len(cases) > 10 or len(code) > 50000:
        return {
            **unavailable,
            "status": "invalid",
            "message": "Invalid code or test cases.",
        }
    results = []
    deadline = monotonic() + EXECUTION_TIMEOUT
    for case in cases:
        args = case["args"]
        if language == "javascript":
            source = (
                code
                + "\nPromise.resolve("
                + function_name
                + "(..."
                + json.dumps(args)
                + ")).then(x=>console.log(JSON.stringify(x))).catch(()=>process.exit(1));"
            )
        else:
            source = (
                code
                + "\nimport json\nprint(json.dumps("
                + function_name
                + "(*json.loads("
                + repr(json.dumps(args))
                + "))))\n"
            )
        body = {
            "source_code": base64.b64encode(source.encode()).decode(),
            "language_id": LANGUAGES[language],
            "cpu_time_limit": 2,
            "wall_time_limit": 5,
            "memory_limit": 128000,
            "max_processes_and_or_threads": 16,
            "enable_network": False,
            "max_file_size": 128,
        }
        try:
            data = _submission_result(endpoint, headers, body, min(deadline, monotonic() + CASE_TIMEOUT))
            status = data["status"]["id"]
            output = (
                base64.b64decode(data.get("stdout") or "", validate=True)
                .decode("utf8", errors="replace")
                .strip()
            )
        except HTTPError as error:
            if error.code in {401, 403}:
                return {**unavailable, "reason": "authentication_failed",
                        "message": "The code runner rejected its server credentials. Ask the platform administrator to check the configuration. No correctness score was assigned."}
            if error.code in {429, 503}:
                return {**unavailable, "reason": "provider_busy",
                        "message": "The isolated code runner is busy. Try again shortly; no correctness score was assigned."}
            return {**unavailable, "reason": "provider_unavailable",
                    "message": "The isolated execution service is unavailable. No correctness score was assigned."}
        except TimeoutError:
            return {**unavailable, "reason": "execution_timeout",
                    "message": "The isolated code runner did not finish in time. Try again shortly; no correctness score was assigned."}
        except (
            URLError,
            ValueError,
            KeyError,
            OSError,
            TypeError,
            RecursionError,
        ):
            return {
                **unavailable,
                "reason": "provider_unavailable",
                "message": "The isolated execution service is unavailable. No correctness score was assigned.",
            }
        actual = None
        valid_output = False
        if status == 3 and output:
            try:
                actual = strict_json(output.splitlines()[-1])
                valid_output = True
            except (ValueError, RecursionError):
                pass
        matches = same_json_value(actual, case["expected"])
        if case.get("unordered_pair") and isinstance(actual, list) and len(actual) == 2:
            matches = matches or same_json_value(actual[::-1], case["expected"])
        success = status == 3 and valid_output and matches
        result = {
                "passed": success,
                "actual": actual,
                "status": str(data["status"].get("description", "Unknown"))[:200],
        }
        if include_diagnostics:
            result["has_return_value"] = valid_output
            encoded = data.get("compile_output") or data.get("stderr")
            if status != 3 and isinstance(encoded, str):
                try:
                    result["diagnostic"] = base64.b64decode(encoded, validate=True).decode(
                        "utf8", errors="replace"
                    ).strip()[:1200]
                except ValueError:
                    pass
        results.append(result)
    return {
        "status": "evaluated",
        "passed": sum(r["passed"] for r in results),
        "total": len(results),
        "results": results,
    }


def run_problem(problem_id, code, language):
    from app.interview_flow import PROBLEMS

    problem = PROBLEMS.get(problem_id)
    if not problem:
        return {
            "status": "invalid",
            "passed": 0,
            "total": 0,
            "results": [],
            "message": "Unknown problem.",
        }
    cases = []
    for case in problem["testCases"]:
        value = json.loads(case["input"])
        cases.append(
            {
                "args": value if isinstance(value, list) else [value],
                "expected": json.loads(case["expected"]),
                "unordered_pair": problem_id == "two-sum",
            }
        )
    return execute_cases(code, language, cases)


if __name__ == "__main__":
    import sys

    payload = json.loads(sys.stdin.read())
    print(
        json.dumps(
            execute_cases(payload["code"], payload["language"], payload["cases"])
        )
    )
