"""Judge0 asynchronous protocol and configuration without live submissions."""
import base64
import io
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from app.safe_execution import NoProviderRedirect, execute_cases, execution_endpoint, runner_configuration, strict_json


ENV = {"JUDGE0_API_URL": "https://runner.example.test", "JUDGE0_API_KEY": "",
       "JUDGE0_AUTH_HEADER": "X-Auth-Token", "JUDGE0_API_HOST": "",
       "JUDGE0_CASE_TIMEOUT_SECONDS": "12", "JUDGE0_RUN_TIMEOUT_SECONDS": "30"}
CASES = [{"args": [2, 3], "expected": 5}]


def response(**values):
    return io.BytesIO(json.dumps(values).encode())


def completed(value=5, status=3):
    return response(status={"id": status, "description": "Synthetic result"},
                    stdout=base64.b64encode(json.dumps(value).encode()).decode())


class RunnerProtocolTests(unittest.TestCase):
    def test_configured_queue_budgets_allow_slow_provider_without_raising_program_limits(self):
        clock = [0]
        class DelayedResponse(io.BytesIO):
            def read1(self, count):
                value = super().read1(count)
                clock[0] = 20
                return value
        with patch.dict(os.environ, {**ENV, "JUDGE0_CASE_TIMEOUT_SECONDS": "30", "JUDGE0_RUN_TIMEOUT_SECONDS": "90"}), patch(
                "app.safe_execution.monotonic", side_effect=lambda: clock[0]), patch(
                "app.safe_execution.urlopen", return_value=DelayedResponse(completed().getvalue())) as provider:
            result = execute_cases("pass", "python", CASES)
        self.assertEqual(result["status"], "evaluated")
        self.assertEqual(result["passed"], 1)
        limits = json.loads(provider.call_args.args[0].data)
        self.assertEqual(limits["cpu_time_limit"], 2)
        self.assertEqual(limits["wall_time_limit"], 5)
        self.assertEqual(limits["memory_limit"], 128000)
        self.assertFalse(limits["enable_network"])

    def test_real_judge0_wrapped_base64_and_trailing_newlines_are_decoded(self):
        value = "synthetic-output-" * 20
        encoded = base64.b64encode(json.dumps(value).encode()).decode()
        wrapped = "\r\n".join(encoded[index:index + 60] for index in range(0, len(encoded), 60)) + "\n"
        with patch.dict(os.environ, ENV), patch("app.safe_execution.urlopen", return_value=response(
                status={"id": 3, "description": "Accepted"}, stdout=wrapped)):
            result = execute_cases("pass", "python", [{"args": [], "expected": value}])
        self.assertEqual(result["status"], "evaluated")
        self.assertEqual(result["passed"], 1)
        self.assertEqual(result["results"][0]["actual"], value)

    def test_wrapped_diagnostics_stay_bounded_and_non_base64_characters_are_rejected(self):
        diagnostic = base64.encodebytes(("Syntax error " + "x" * 1500).encode()).decode()
        with patch.dict(os.environ, ENV), patch("app.safe_execution.urlopen", return_value=response(
                status={"id": 6, "description": "Compilation Error"}, compile_output=diagnostic)):
            result = execute_cases("pass", "python", CASES, include_diagnostics=True)
        self.assertTrue(result["results"][0]["diagnostic"].startswith("Syntax error"))
        self.assertEqual(len(result["results"][0]["diagnostic"]), 1200)
        for invalid in ["NQ==!\n", "NQ==\u00a0", "NQ==\u2003"]:
            with self.subTest(invalid=invalid), patch.dict(os.environ, ENV), patch(
                    "app.safe_execution.urlopen", return_value=response(status={"id": 3}, stdout=invalid)):
                result = execute_cases("pass", "python", CASES)
                self.assertEqual(result["status"], "unavailable")
                self.assertEqual(result["results"], [])

    def test_submission_polls_queued_then_running_until_a_real_completed_result(self):
        replies = [response(token="synthetic-token"),
                   response(token="synthetic-token", status={"id": 1}),
                   response(token="synthetic-token", status={"id": 2}), completed()]
        with patch.dict(os.environ, ENV), patch("app.safe_execution.sleep"), patch(
                "app.safe_execution.urlopen", side_effect=replies) as provider:
            result = execute_cases("function solve(a,b){return a+b}", "javascript", CASES)
        self.assertEqual(result["status"], "evaluated")
        self.assertEqual(result["passed"], 1)
        self.assertEqual(provider.call_count, 4)
        creation = provider.call_args_list[0].args[0]
        self.assertIn("wait=false", creation.full_url)
        self.assertEqual(creation.get_method(), "POST")
        for call in provider.call_args_list[1:]:
            self.assertIn("/submissions/synthetic-token?base64_encoded=true", call.args[0].full_url)
            self.assertEqual(call.args[0].get_method(), "GET")
        limits = json.loads(creation.data)
        self.assertFalse(limits["enable_network"])
        self.assertEqual(limits["cpu_time_limit"], 2)
        self.assertEqual(limits["wall_time_limit"], 5)
        self.assertNotIn("expected_output", limits)
        self.assertTrue(all(0 < call.kwargs["timeout"] <= 8 for call in provider.call_args_list))

    def test_authentication_headers_are_sent_on_both_create_and_poll_requests(self):
        modes = [{"JUDGE0_API_KEY": "synthetic-private-token"},
                 {"JUDGE0_API_KEY": "synthetic-gateway-token", "JUDGE0_AUTH_HEADER": "X-RapidAPI-Key",
                  "JUDGE0_API_HOST": "runner.example.test"}]
        for mode in modes:
            with self.subTest(mode=mode), patch.dict(os.environ, {**ENV, **mode}), patch("app.safe_execution.sleep"), patch(
                    "app.safe_execution.urlopen", side_effect=[response(token="token"), completed()]) as provider:
                self.assertEqual(execute_cases("pass", "python", CASES)["passed"], 1)
                for call in provider.call_args_list:
                    headers = {name.lower(): value for name, value in call.args[0].header_items()}
                    self.assertEqual(headers[mode.get("JUDGE0_AUTH_HEADER", "X-Auth-Token").lower()], mode["JUDGE0_API_KEY"])
                    if mode.get("JUDGE0_API_HOST"):
                        self.assertEqual(headers["x-rapidapi-host"], mode["JUDGE0_API_HOST"])

    def test_auth_failure_busy_and_network_timeout_are_not_failed_candidate_tests(self):
        for code, reason in [(401, "authentication_failed"), (403, "authentication_failed"),
                             (429, "provider_busy"), (503, "provider_busy"), (500, "provider_unavailable")]:
            with self.subTest(code=code), patch.dict(os.environ, ENV), patch("app.safe_execution.urlopen", side_effect=HTTPError(
                    ENV["JUDGE0_API_URL"], code, "Synthetic provider error", {}, None)):
                result = execute_cases("pass", "python", CASES)
                self.assertEqual(result["status"], "unavailable")
                self.assertEqual(result["reason"], reason)
                self.assertEqual(result["results"], [])
                self.assertNotIn("runner.example.test", json.dumps(result))
        for error in [TimeoutError(), URLError("synthetic-network-failure")]:
            with self.subTest(error=type(error)), patch.dict(os.environ, ENV), patch("app.safe_execution.urlopen", side_effect=error):
                self.assertEqual(execute_cases("pass", "python", CASES)["status"], "unavailable")

    def test_pending_forever_stops_after_a_bounded_number_of_polls(self):
        with patch.dict(os.environ, ENV), patch("app.safe_execution.POLL_ATTEMPTS", 3), patch(
                "app.safe_execution.sleep"), patch("app.safe_execution.urlopen", side_effect=lambda *args, **kwargs:
                    response(token="token", status={"id": 2})) as provider:
            result = execute_cases("pass", "python", CASES)
        self.assertEqual(provider.call_count, 4)
        self.assertEqual(result["reason"], "execution_timeout")
        self.assertEqual(result["status"], "unavailable")

    def test_whole_run_budget_stops_later_cases_without_assigning_partial_correctness(self):
        clock = [0]
        def delayed_response(*args, **kwargs):
            clock[0] = 31
            return completed()
        with patch.dict(os.environ, ENV), patch("app.safe_execution.monotonic", side_effect=lambda: clock[0]), patch(
                "app.safe_execution.urlopen", side_effect=delayed_response) as provider:
            result = execute_cases("pass", "python", CASES * 2)
        self.assertEqual(provider.call_count, 1)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["reason"], "execution_timeout")
        self.assertEqual(result["results"], [])
        self.assertEqual(result["passed"], 0)

    def test_response_completed_after_case_deadline_is_not_graded(self):
        clock = [0]
        class LateResponse(io.BytesIO):
            def read1(self, count):
                value = super().read1(count)
                clock[0] = 13
                return value
        late = LateResponse(completed().getvalue())
        with patch.dict(os.environ, ENV), patch("app.safe_execution.monotonic", side_effect=lambda: clock[0]), patch(
                "app.safe_execution.urlopen", return_value=late):
            result = execute_cases("pass", "python", CASES)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["reason"], "execution_timeout")
        self.assertEqual(result["results"], [])

    def test_slow_incremental_reads_reduce_socket_timeouts_and_stop_at_deadline(self):
        clock, timeouts = [0], []
        class SlowResponse(io.BytesIO):
            fp = SimpleNamespace(raw=SimpleNamespace(_sock=SimpleNamespace(settimeout=timeouts.append)))
            def read1(self, count):
                value = super().read1(min(1, count))
                clock[0] += 2
                return value
        slow = SlowResponse(completed().getvalue())
        with patch.dict(os.environ, ENV), patch("app.safe_execution.monotonic", side_effect=lambda: clock[0]), patch(
                "app.safe_execution.urlopen", return_value=slow):
            result = execute_cases("pass", "python", CASES)
        self.assertEqual(result["reason"], "execution_timeout")
        self.assertEqual(clock[0], 12)
        self.assertEqual(timeouts, [8, 8, 8, 6, 4, 2])
        self.assertEqual(result["results"], [])

    def test_read_only_response_fallback_retains_deadline_checks(self):
        clock = [0]
        class ReadOnlyResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return None
            def read(self, count):
                clock[0] = 31
                return completed().getvalue()
        with patch.dict(os.environ, ENV), patch("app.safe_execution.monotonic", side_effect=lambda: clock[0]), patch(
                "app.safe_execution.urlopen", return_value=ReadOnlyResponse()):
            result = execute_cases("pass", "python", CASES)
        self.assertEqual(result["reason"], "execution_timeout")
        self.assertEqual(result["results"], [])

    def test_deadline_during_stdout_normalization_does_not_assign_a_score(self):
        clock = [0]
        def delayed_parse(value):
            result = strict_json(value)
            if isinstance(value, str):
                clock[0] = 13
            return result
        with patch.dict(os.environ, ENV), patch("app.safe_execution.monotonic", side_effect=lambda: clock[0]), patch(
                "app.safe_execution.urlopen", return_value=completed()), patch(
                "app.safe_execution.strict_json", side_effect=delayed_parse):
            result = execute_cases("pass", "python", CASES)
        self.assertEqual(result["reason"], "execution_timeout")
        self.assertEqual(result["results"], [])

    def test_untrusted_tokens_cannot_redirect_poll_requests_or_add_query_parameters(self):
        for token in ["../other", "https://elsewhere.test", "token?secret=yes", "token\r\nheader", 42, "x" * 129]:
            with self.subTest(token=token), patch.dict(os.environ, ENV), patch(
                    "app.safe_execution.urlopen", return_value=response(token=token)) as provider:
                result = execute_cases("pass", "python", CASES)
                self.assertEqual(result["status"], "unavailable")
                self.assertEqual(provider.call_count, 1)

    def test_provider_internal_error_is_unavailable_and_compilation_error_is_observed_failure(self):
        for status, expected in [(13, "unavailable"), (6, "evaluated")]:
            with patch.dict(os.environ, ENV), patch("app.safe_execution.urlopen", return_value=completed(status=status)):
                result = execute_cases("pass", "python", CASES)
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["passed"], 0)

    def test_redirect_handler_never_forwards_auth_or_submitted_code(self):
        self.assertIsNone(NoProviderRedirect().redirect_request(None, None, 302, "Found", {}, "https://other.example.test"))


class RunnerConfigurationTests(unittest.TestCase):
    def test_time_budgets_have_bounded_positive_finite_values_and_case_fits_run(self):
        invalid = [{"JUDGE0_CASE_TIMEOUT_SECONDS": value} for value in ["", "0", "-1", "nan", "inf", "1e999", "61", "True", "1_2"]]
        invalid += [{"JUDGE0_RUN_TIMEOUT_SECONDS": value} for value in ["0", "-1", "NaN", "Infinity", "121"]]
        invalid.append({"JUDGE0_CASE_TIMEOUT_SECONDS": "40", "JUDGE0_RUN_TIMEOUT_SECONDS": "30"})
        for update in invalid:
            with self.subTest(update=update), patch.dict(os.environ, {**ENV, **update}), patch("app.safe_execution.urlopen") as provider:
                state = runner_configuration()
                self.assertEqual(state["status"], "misconfigured")
                result = execute_cases("pass", "python", CASES)
                self.assertEqual(result["reason"], "configuration_invalid")
                provider.assert_not_called()
        for update in [{"JUDGE0_CASE_TIMEOUT_SECONDS": "30", "JUDGE0_RUN_TIMEOUT_SECONDS": "90"},
                       {"JUDGE0_CASE_TIMEOUT_SECONDS": "60", "JUDGE0_RUN_TIMEOUT_SECONDS": "120"},
                       {"JUDGE0_CASE_TIMEOUT_SECONDS": "0.5", "JUDGE0_RUN_TIMEOUT_SECONDS": "1.5"}]:
            with self.subTest(update=update), patch.dict(os.environ, {**ENV, **update}):
                self.assertTrue(runner_configuration()["configured"])

    def test_public_state_does_not_claim_health_or_expose_configuration_values(self):
        with patch.dict(os.environ, {**ENV, "JUDGE0_API_KEY": "private-synthetic-secret"}):
            state = runner_configuration()
            self.assertTrue(state["configured"])
            self.assertEqual(state["status"], "configured")
            self.assertNotIn("private-synthetic-secret", json.dumps(state))
            self.assertNotIn("runner.example.test", json.dumps(state))
            self.assertIn("checked when", state["message"])
        with patch.dict(os.environ, {**ENV, "JUDGE0_API_URL": ""}):
            self.assertEqual(runner_configuration()["status"], "unconfigured")
            self.assertEqual(execution_endpoint(), "")

    def test_invalid_urls_fail_before_any_request_without_disclosing_secrets(self):
        for url in ["ftp://runner.example.test", "https://user:synthetic-password@runner.example.test",
                    "https://runner.example.test?key=synthetic-secret", "https://runner.example.test#fragment",
                    "https://runner.example.test:invalid", "https://runner.example.test/a\r\nInjected:yes",
                    "https://runner.example.test\\path", "not-a-url"]:
            with self.subTest(url=url), patch.dict(os.environ, {**ENV, "JUDGE0_API_URL": url}), patch(
                    "app.safe_execution.urlopen") as provider:
                state = runner_configuration()
                self.assertEqual(state["status"], "misconfigured")
                self.assertEqual(execution_endpoint(), "")
                result = execute_cases("pass", "python", CASES)
                self.assertEqual(result["reason"], "configuration_invalid")
                self.assertNotIn("synthetic-secret", json.dumps(state))
                self.assertNotIn("synthetic-password", json.dumps(state))
                provider.assert_not_called()

    def test_invalid_header_and_gateway_configuration_are_rejected(self):
        for update in [{"JUDGE0_AUTH_HEADER": "Bad Header"}, {"JUDGE0_AUTH_HEADER": "Host"},
                       {"JUDGE0_API_KEY": "a\r\nInjected: yes"}, {"JUDGE0_API_HOST": "https://bad.example.test"},
                       {"JUDGE0_API_HOST": "invalid..hostname"}, {"JUDGE0_AUTH_HEADER": "X-RapidAPI-Key"}]:
            with self.subTest(update=update), patch.dict(os.environ, {**ENV, **update}):
                self.assertFalse(runner_configuration()["configured"])


if __name__ == "__main__":
    unittest.main()
