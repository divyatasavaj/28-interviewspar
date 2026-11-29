"""Judge0 asynchronous protocol and configuration without live submissions."""
import base64
import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from app.safe_execution import NoProviderRedirect, execute_cases, execution_endpoint, runner_configuration


ENV = {"JUDGE0_API_URL": "https://runner.example.test", "JUDGE0_API_KEY": "",
       "JUDGE0_AUTH_HEADER": "X-Auth-Token", "JUDGE0_API_HOST": ""}
CASES = [{"args": [2, 3], "expected": 5}]


def response(**values):
    return io.BytesIO(json.dumps(values).encode())


def completed(value=5, status=3):
    return response(status={"id": status, "description": "Synthetic result"},
                    stdout=base64.b64encode(json.dumps(value).encode()).decode())


class RunnerProtocolTests(unittest.TestCase):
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
        with patch.dict(os.environ, ENV), patch("app.safe_execution.monotonic", side_effect=[0, 0, 0, 31, 31]), patch(
                "app.safe_execution.urlopen", return_value=completed()) as provider:
            result = execute_cases("pass", "python", CASES * 2)
        self.assertEqual(provider.call_count, 1)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["reason"], "execution_timeout")
        self.assertEqual(result["results"], [])
        self.assertEqual(result["passed"], 0)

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
