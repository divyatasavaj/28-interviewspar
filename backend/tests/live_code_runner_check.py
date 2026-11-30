"""Real sample → submission → report check using a configured isolated runner.

Requires a local test MongoDB URL. Creates/deletes only its unique database;
programs execute in Judge0, never in the API process. Uses synthetic accounts.
"""
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit
from uuid import uuid4

from dotenv import load_dotenv
from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo import MongoClient

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
load_dotenv(BACKEND / ".env")
uri = os.environ["MONGODB_URL"]
assert urlsplit(uri).hostname in {"localhost", "127.0.0.1"}, "Use a local disposable database."
database = "code_runner_check_" + uuid4().hex
os.environ.update(MONGODB_DATABASE=database, JWT_SECRET="synthetic-code-runner-acceptance-secret",
                  SMTP_HOST="", SMTP_FROM="", GROQ_API_KEY="")
from main import app

JAVASCRIPT = """function solve(covered, limit) {
  let result = [], start = 1;
  for (const id of covered) {
    if (start < id) result.push([start, id - 1]);
    start = id + 1;
  }
  if (start <= limit) result.push([start, limit]);
  return result;
}"""
PYTHON = """def solve(covered, limit):
    result, start = [], 1
    for item in covered:
        if start < item:
            result.append([start, item - 1])
        start = item + 1
    if start <= limit:
        result.append([start, limit])
    return result
"""


def run(client, db):
    config = client.get("/api/policies").json()
    account = client.post("/api/auth/signup", json={"name": "Synthetic Coding Student",
        "email": "synthetic-coding@example.com", "password": "Synthetic-coding-password-723",
        "accepted_terms": True, "terms_version": config["terms_version"], "privacy_version": config["privacy_version"]})
    assert account.status_code == 201, account.text
    headers = {"Authorization": "Bearer " + account.json()["access_token"]}

    def call(method, path, body=None):
        response = client.request(method, "/api" + path, headers=headers,
                                  **({"json": body} if body is not None else {}))
        assert response.status_code in {200, 201}, (path, response.status_code, response.text[:500])
        return response.json()

    assert call("GET", "/code/runner")["configured"], "Configure an isolated runner before this check."
    session = call("POST", "/interview/start", {"domain": "QA", "experience_level": "junior",
        "persona": "technical", "coding_only": True, "save_consent": True, "duration_minutes": 30})
    session_id = session["session_id"]
    while (session.get("current_question") or {}).get("problem_id") != "qa-ranges":
        assert session["status"] == "active", "Missing coverage exercise was not available."
        session = call("POST", "/interview/answer", {"session_id": session_id,
            "question_id": session["current_question"]["id"], "request_id": uuid4().hex,
            "version": session["version"], "skipped": True})
    question = session["current_question"]
    for language, code in [("javascript", JAVASCRIPT), ("python", PYTHON)]:
        result = call("POST", "/code/run", {"session_id": session_id, "problem_id": "qa-ranges", "language": language, "code": code})
        assert result["status"] == "evaluated" and result["passed"] == result["total"] == 2, result
        print("PASS " + language + ": screenshot exercise passed 2/2 real samples", flush=True)
    wrong = call("POST", "/code/run", {"session_id": session_id, "problem_id": "qa-ranges",
        "language": "javascript", "code": "function solve(covered, limit) { return 999; }"})
    assert wrong["status"] == "evaluated" and wrong["passed"] == 0, wrong
    assert all(row["has_return_value"] and row["actual"] == 999 for row in wrong["results"])
    print("PASS wrong code produces observed failures and returned values", flush=True)
    call("POST", "/interview/answer", {"session_id": session_id, "question_id": question["id"],
        "request_id": uuid4().hex, "version": session["version"], "code": JAVASCRIPT, "language": "javascript"})
    row = db.interview_sessions.find_one({"_id": ObjectId(session_id)})
    evaluation = row["answers"][-1]["evaluation"]
    assert evaluation["source"] == "isolated-code-tests"
    result = evaluation["code_result"]
    assert result["status"] == "evaluated" and result["passed"] == result["total"] and result["hidden_total"] > 0
    call("POST", "/interview/" + session_id + "/complete")
    report = call("GET", "/interview/" + session_id + "/feedback")
    saved = next(row for row in report["qa_pairs"] if row["question_id"] == question["id"])
    saved_result = saved["evaluation"]["code_result"]
    assert saved_result["status"] == "evaluated" and saved_result["passed"] == saved_result["total"]
    print("PASS submitted solution runs hidden tests and appears in saved feedback", flush=True)


mongo = MongoClient(uri, serverSelectionTimeoutMS=5000)
try:
    with TestClient(app) as client:
        run(client, mongo[database])
finally:
    mongo.drop_database(database)
    mongo.close()
    print("Disposable coding database cleaned.", flush=True)
