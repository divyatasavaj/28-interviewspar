"""Verify the persistent demo pack using an isolated local test database.

Run with MONGODB_URL identifying a local replica set. This creates and cleans
only its own reserved test databases. No email, AI, code, meetings, or payments
are sent to real providers.
"""
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient
from pymongo import MongoClient
from bson.codec_options import CodecOptions

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
URI = os.getenv("MONGODB_URL", "mongodb://127.0.0.1:27037/?replicaSet=interviewspar_demo")
assert urlsplit(URI).hostname in {"localhost", "127.0.0.1", "::1"}, "Use a local test database."
DATABASE = "interviewspar_demo_test_" + uuid4().hex
REJECTED_DATABASE = "unreserved_demo_check_" + uuid4().hex
os.environ.update(MONGODB_URL=URI, MONGODB_DATABASE=DATABASE,
                  JWT_SECRET="synthetic-demo-check-secret-with-enough-entropy",
                  SMTP_HOST="", SMTP_FROM="", GROQ_API_KEY="", JUDGE0_API_URL="",
                  JUDGE0_API_KEY="", JUDGE0_CASE_TIMEOUT_SECONDS="12", JUDGE0_RUN_TIMEOUT_SECONDS="30")

from app.demo_data import ACCOUNTS as SEEDED_ACCOUNTS, DEMO_PASSWORD as PASSWORD, seed_demo
from main import app

ACCOUNTS = {('pending' if role == 'expert_pending' else role): account['email']
            for role, account in SEEDED_ACCOUNTS.items()}


def run(client, db, fixtures):
    checks = []

    def check(label, condition=True):
        assert condition, label
        checks.append(label)
        print("PASS " + label, flush=True)

    manifest = seed_demo(db, fixtures_dir=fixtures, include_edge_cases=True)
    counts = {name: db[name].count_documents({}) for name in db.list_collection_names()}
    seed_demo(db, fixtures_dir=fixtures, include_edge_cases=True)
    check("Seeding twice preserves records and avoids duplicate accounts/history",
          counts == {name: db[name].count_documents({}) for name in db.list_collection_names()})

    tokens, users = {}, {}
    for role, email in ACCOUNTS.items():
        result = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        assert result.status_code == 200, (role, result.status_code, result.text[:500])
        tokens[role] = {"Authorization": "Bearer " + result.json()["access_token"]}
        users[role] = db.users.find_one({"email": email})
    check("All nine advertised demo accounts can sign in")

    def call(path, role="student", status=200):
        result = client.get("/api" + path, headers=tokens[role])
        assert result.status_code == status, (path, role, result.status_code, result.text[:500])
        return result.json()

    sessions = call("/interview/sessions")
    completed = [row for row in sessions if row["status"] == "completed"]
    active = [row for row in sessions if row["status"] == "active"]
    assert len(completed) >= 3 and active
    for row in completed:
        report = call("/interview/" + row["session_id"] + "/feedback")
        assert report["qa_pairs"] and report["session_id"] == row["session_id"]
    active_session = call("/interview/" + active[0]["session_id"])
    check("Dashboard history, completed reports, and resumable practice are valid",
          bool(active_session["current_question"]))
    call("/interview/" + completed[0]["session_id"] + "/feedback", "candidate", 404)
    check("Practice reports remain owned by the student account")

    preparation = call("/preparation")
    reminder = call("/preparation/reminders")
    check("Preparation has an editable plan, checklist progress and live bookmark references",
          bool(preparation["plan"] and preparation["plan"]["tasks"] and preparation["checks"] and preparation["bookmarks"]))
    check("Demo reminder delivery is disabled", reminder["settings"].get("enabled") is False)
    check("Skill progress has comparable coaching attempts", bool(call("/interview/skill-progress")["skills"]))

    resume = call("/resume/latest")
    structured = call("/resume/analysis/latest")
    role_fit = call("/resume/analysis/role-fit")
    assessment = call("/resume/analysis/match/latest?mode=job_description")
    check("Resume and job-description comparison satisfy their real response schemas",
          bool(resume["analysis"] and structured["analysis"] and role_fit["roles"] and assessment["assessment_id"]))
    check("Synthetic sample files are available for manual upload/paste", any(Path(fixtures).iterdir()))

    company = call("/recruitment/workspace", "company")
    org = next(row for row in company["organizations"] if row["kind"] == "company")
    org_id = org["_id"]
    jobs = call(f"/recruitment/organizations/{org_id}/openings", "company")
    templates = call(f"/recruitment/organizations/{org_id}/templates", "company")
    bookings = call(f"/recruitment/organizations/{org_id}/bookings?limit=100", "company")["items"]
    check("Company opens populated jobs, reusable rubrics and candidate states",
          bool(jobs["items"] and templates["items"] and len(bookings) >= 6))
    awards = call(f"/recruitment/work-allocations?org_id={org_id}", "company")["items"]
    award = next(row for row in awards if row["_id"] == manifest["workflow_examples"]["allocated_opportunity_id"])
    check("Company's awarded batch fixes interviewer, student count, offered pay and rubric",
          award["allocated_interviewer_id"] == str(users["interviewer"]["_id"])
          and award["fee_per_interview_minor"] == 100000
          and award["total_fee_minor"] == award["planned_interviews"] * 100000
          and award["evaluation_criteria"] == jobs["items"][0]["criteria"]
          and award["booked_interviews"] < award["planned_interviews"])
    expert_awards = call("/recruitment/work-allocations", "interviewer")["items"]
    board = call("/recruitment/interviewer-opportunities", "interviewer")["items"]
    check("Interviewer sees their accepted batch and another complete open posting",
          any(row["_id"] == award["_id"] for row in expert_awards)
          and any(row["terms_complete"] and row["evaluation_criteria"] and row["fee_per_interview_minor"] for row in board))
    call(f"/recruitment/work-allocations?org_id={org_id}", "candidate", 404)
    quoted = next(row for row in bookings if row.get("quote"))
    statement = call(f"/recruitment/bookings/{quoted['_id']}/statement", "company")
    check("Seeded finance opens an explicitly simulated statement",
          statement["mode"] == "test" and statement["valid_tax_invoice"] is False)
    candidate = call("/recruitment/my-bookings?role=candidate&limit=100", "candidate")["items"]
    expert = call("/recruitment/my-bookings?role=interviewer&limit=100", "interviewer")["items"]
    check("Candidate and interviewer histories are scoped and populated", bool(candidate and expert))
    for row in candidate:
        assert "internal_notes" not in (row.get("evaluation") or {})
        assert "allocation_snapshot" not in row
        if not row["feedback_released"]:
            assert not row.get("evaluation")
    check("Candidates see only explicitly released feedback without internal notes")
    check("Released and unreleased demo interviews can both be inspected",
          any(row["feedback_released"] for row in candidate) and any(not row["feedback_released"] for row in candidate))
    call(f"/recruitment/bookings/{candidate[0]['_id']}/quality-review", "candidate", 404)

    scheduled = next(row for row in candidate if row["status"] == "scheduled")
    exported = call(f"/recruitment/bookings/{scheduled['_id']}/calendar", "candidate")
    check("Confirmed candidate calendar export works", "STATUS:CONFIRMED" in exported["content"])
    waiting = next(row for row in bookings if row["status"] == "awaiting_assignment")
    profile = users["interviewer"]
    allocation_id = manifest["workflow_examples"]["allocated_opportunity_id"]
    slots = call(f"/recruitment/bookings/{waiting['_id']}/slots?allocation_id={allocation_id}&duration_minutes=30", "company")
    check("Waiting interview has shared free slots to try", bool(slots["items"]))

    college = call("/recruitment/workspace", "college")
    college_id = next(row["_id"] for row in college["organizations"] if row["kind"] == "college")
    roster = call(f"/recruitment/organizations/{college_id}/students", "college")["items"]
    placements = call(f"/recruitment/organizations/{college_id}/placement-progress", "college")["items"]
    assert roster and placements
    for row in placements:
        assert "meeting_url" not in row and "internal_notes" not in (row.get("evaluation") or {})
    check("College roster/referrals load with limited placement visibility")

    admin = call("/recruitment/admin", "admin")
    check("Administrator has verification, test pricing, disputes and oversight data",
          all(admin[key] for key in ("organizations", "professionals", "policies", "cases", "bookings")))
    quality = call("/recruitment/quality", "admin")
    check("Interviewer quality oversight is populated", bool(quality["items"]))
    updates = call("/recruitment/notifications", "candidate")
    check("Candidate updates inbox is populated", bool(updates["items"]))
    pending = call("/recruitment/workspace", "pending")
    check("Pending interviewer sees their pending profile", pending["professional"]["status"] == "pending")
    unverified = call("/recruitment/workspace", "unverified")
    check("Unverified account remains unverified", unverified["user"]["email_verified"] is False)
    readonly = call("/recruitment/workspace", "teammate")
    check("Read-only teammate has viewer membership", any(row["access"] == "viewer" for row in readonly["organizations"]))
    call("/recruitment/admin", "teammate", 403)
    blocked = client.post(f"/api/recruitment/organizations/{org_id}/templates", headers=tokens["teammate"],
                          json={"name": "Must not be created", "opening": templates["items"][0]["opening"]})
    assert blocked.status_code == 404, blocked.text
    blocked = client.post("/api/recruitment/organizations", headers=tokens["unverified"],
                          json={"name": "Must not be created", "kind": "company"})
    assert blocked.status_code == 403, blocked.text
    check("Viewer writes and unverified organization creation are blocked")

    own_requests = call("/policies/requests")
    all_requests = call("/policies/requests?scope=all", "admin")
    call("/policies/requests?scope=all", "candidate", 403)
    check("Private request history and administrator queue are populated and protected",
          bool(own_requests["items"]) and len(all_requests["items"]) >= len(own_requests["items"]))
    check("No live financial records or email opt-ins are seeded",
          db.recruitment_ledger.count_documents({"mode": {"$ne": "test"}}) == 0
          and db.users.count_documents({"recruitment_email_updates": True}) == 0)

    created = client.post("/api/policies/requests", headers=tokens["student"],
                          json={"kind": "access", "message": "Demo verification request created through the normal product flow."})
    assert created.status_code == 201, created.text
    created_request = created.json()["_id"]

    verify_token = parse_qs(urlsplit(manifest["account_links"]["verify"]["path"]).fragment)["token"][0]
    verified = client.post("/api/auth/verify-email", json={"token": verify_token})
    assert verified.status_code == 200, verified.text
    assert client.post("/api/auth/verify-email", json={"token": verify_token}).status_code == 400
    check("Printed verification link verifies only the demo account and is single-use")
    reset = manifest["account_links"]["reset"]
    reset_token = parse_qs(urlsplit(reset["path"]).fragment)["token"][0]
    changed = client.post("/api/auth/reset-password", json={"token": reset_token, "password": "DemoReset@123"})
    assert changed.status_code == 200, changed.text
    assert client.get("/api/auth/me", headers=tokens["unverified"]).status_code == 401
    login = client.post("/api/auth/login", json={"email": reset["email"], "password": "DemoReset@123"})
    check("Printed reset link changes a demo password and revokes its old token", login.status_code == 200)

    student_id = users["student"]["_id"]
    db.users.update_one({"_id": student_id}, {"$set": {"name": "Demo student edited during verification"}})
    seed_demo(db, fixtures_dir=fixtures, include_edge_cases=True)
    check("Rerunning the seed preserves edits made while testing",
          db.users.find_one({"_id": student_id})["name"] == "Demo student edited during verification")
    before_repair = {name: db[name].count_documents({}) for name in db.list_collection_names()}
    repaired = seed_demo(db, refresh_logins=True, fixtures_dir=fixtures)
    check("Login repair preserves account IDs, saved test work and collection counts",
          repaired["accounts"]["student"]["id"] == str(student_id)
          and db.users.find_one({"_id": student_id})["name"] == "Demo student edited during verification"
          and db.privacy_requests.find_one({"_id": created_request}) is not None
          and before_repair == {name: db[name].count_documents({}) for name in db.list_collection_names()})
    check("Login repair revokes prior demo sessions",
          client.get("/api/auth/me", headers=tokens["student"]).status_code == 401)
    for role, email in ACCOUNTS.items():
        restored = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        assert restored.status_code == 200, (role, restored.status_code, restored.text[:500])
    check("All nine simple credentials work after repairing changed test passwords")
    seed_demo(db, reset=True, fixtures_dir=fixtures, include_edge_cases=True)
    check("Explicit demo reset restores fresh account data",
          db.users.find_one({"email": ACCOUNTS["student"]})["name"] != "Demo student edited during verification"
          and db.privacy_requests.find_one({"_id": created_request}) is None)
    check("Demo reset preserves indexes and signs out previous demo sessions",
          len(list(db.recruitment_bookings.list_indexes())) > 1
          and client.get("/api/auth/me", headers=tokens["student"]).status_code == 401)
    assert client.post("/api/auth/login", json={"email": ACCOUNTS["unverified"], "password": PASSWORD}).status_code == 200
    print("Demo seed checks passed: " + str(len(checks)), flush=True)


mongo = MongoClient(URI, serverSelectionTimeoutMS=5000)
try:
    with tempfile.TemporaryDirectory(prefix="interviewspar-demo-check-") as fixtures:
        for reset in (False, True):
            rejected = False
            try:
                seed_demo(mongo[REJECTED_DATABASE], reset=reset, fixtures_dir=fixtures)
            except (ValueError, RuntimeError):
                rejected = True
            assert rejected and not mongo[REJECTED_DATABASE].list_collection_names(), "Seeder must reject unreserved databases before writing."
        print("PASS Seed/reset guards reject unreserved databases before writing", flush=True)
        with TestClient(app) as client:
            run(client, mongo[DATABASE].with_options(codec_options=CodecOptions(tz_aware=True)), fixtures)
finally:
    mongo.drop_database(DATABASE)
    mongo.drop_database(REJECTED_DATABASE)
    mongo.close()
    print("Disposable demo verification databases cleaned.", flush=True)
