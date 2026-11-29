"""Operator smoke check using synthetic code only; no MongoDB or student data."""
import argparse
from pathlib import Path
import sys

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.safe_execution import execute_cases, runner_configuration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-limits", action="store_true",
                        help="Also send a synthetic infinite loop to verify provider time limits.")
    options = parser.parse_args()
    load_dotenv(BACKEND / ".env", override=False)
    state = runner_configuration()
    if not state["configured"]:
        print("Runner check stopped: " + state["message"])
        return 2
    cases = [{"args": [2, 3], "expected": 5}, {"args": [-2, 3], "expected": 1}]
    solutions = {"python": "def solve(a, b): return a + b",
                 "javascript": "function solve(a, b) { return a + b; }"}
    wrong = {"python": "def solve(a, b): return 999",
             "javascript": "function solve(a, b) { return 999; }"}
    for language, code in solutions.items():
        for label, source, expected in [("correct solution", code, 2), ("wrong solution", wrong[language], 0)]:
            result = execute_cases(source, language, cases)
            if result["status"] != "evaluated" or result["passed"] != expected:
                print(language + " " + label + " check failed: "
                      + result.get("message", "The runner did not return the expected test outcomes."))
                return 1
            print(language + " " + label + ": " + str(result["passed"]) + "/2 passed as expected")
        if options.check_limits:
            loop = "while True: pass" if language == "python" else "while (true) {}"
            result = execute_cases(loop, language, [{"args": [], "expected": None}])
            if (result["status"] != "evaluated" or result["passed"] != 0
                    or not all("time limit" in item["status"].lower() for item in result["results"])):
                print(language + " timeout check failed. Verify isolation and limits before accepting student code.")
                return 1
            print(language + ": time limit enforced")
    print("Synthetic runner checks passed. No student code, interview records or credentials were printed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
