"""Release acceptance against a disposable loopback MongoDB replica-set database."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit
from uuid import uuid4

from bson import ObjectId
from bson.codec_options import CodecOptions
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
URI = os.getenv(
    "MONGODB_URL", "mongodb://127.0.0.1:27037/?replicaSet=interviewspar_demo"
)
assert urlsplit(URI).hostname in {"127.0.0.1", "localhost", "::1"}, (
    "Use a local replica set only."
)
DATABASE = "interviewspar_demo_release_check_" + uuid4().hex[:16]
RESTORE = "interviewspar_restore_" + uuid4().hex[:16]
os.environ.update(
    MONGODB_URL=URI,
    MONGODB_DATABASE=DATABASE,
    JWT_SECRET="synthetic-release-check-auth-secret",
    MFA_ENCRYPTION_KEY=Fernet.generate_key().decode(),
    BACKUP_ENCRYPTION_KEY=Fernet.generate_key().decode(),
    ADMIN_MFA_REQUIRED="false",
    SMTP_HOST="",
    SMTP_FROM="",
    GROQ_API_KEY="",
    JUDGE0_API_URL="",
    JUDGE0_API_KEY="",
)
import main
from app.policies import TERMS_VERSION, PRIVACY_VERSION
from app.recruitment.core import key
from app.recruitment.workflow_updates import generate_reminders
from app.routes.account_security import totp
from scripts.database_backup import backup, export_erasures, restore

PASSWORD = "ReleaseCheck123"


def run(client, db):
    checks = []

    def check(label, condition=True):
        assert condition, label
        checks.append(label)
        print("PASS " + label, flush=True)

    def call(method, path, who=None, body=None, status=200):
        main.requests.clear()  # Scenario isolation only; never changes the running API.
        result = client.request(
            method,
            "/api" + path,
            headers=who["headers"] if who else {},
            **({"json": body} if body is not None else {}),
        )
        assert result.status_code == status, (
            method,
            path,
            result.status_code,
            result.text[:1400],
        )
        return result.json()

    def account(name, is_admin=False):
        result = call(
            "POST",
            "/auth/signup",
            body={
                "name": name,
                "email": name + "@example.com",
                "password": PASSWORD,
                "accepted_terms": True,
                "terms_version": TERMS_VERSION,
                "privacy_version": PRIVACY_VERSION,
            },
            status=201,
        )
        row = db.users.find_one({"email": name + "@example.com"})
        db.users.update_one(
            {"_id": row["_id"]},
            {"$set": {"email_verified": True, "recruitment_admin": is_admin}},
        )
        return {
            "id": str(row["_id"]),
            "email": row["email"],
            "headers": {"Authorization": "Bearer " + result["access_token"]},
        }

    admin, owner, college, learner, teammate, outsider = [
        account(name, name == "operator")
        for name in ("operator", "owner", "college", "learner", "teammate", "outsider")
    ]
    company = call(
        "POST",
        "/recruitment/organizations",
        owner,
        {"name": "Release test company", "kind": "company"},
        201,
    )
    university = call(
        "POST",
        "/recruitment/organizations",
        college,
        {"name": "Release test college", "kind": "college"},
        201,
    )
    for row in (company, university):
        db.recruitment_organizations.update_one(
            {"_id": row["_id"]}, {"$set": {"verification": "approved"}}
        )
    org_id = university["_id"]
    prefix = "/recruitment/organizations/" + org_id + "/students/"
    content = (
        "name,email\nLearner,learner@example.com\nSecond student,second@example.com\n"
    )
    invalid = call(
        "POST",
        prefix + "import-preview",
        college,
        {
            "csv": "name,email\nA,invalid\nB,same@example.com\nC,same@example.com\nD,extra@example.com,extra"
        },
    )
    check(
        "CSV preview reports invalid emails, duplicates and column errors without writes",
        invalid["errors"] == 3 and db.recruitment_students.count_documents({}) == 0,
    )
    call("POST", prefix + "import-preview", outsider, {"csv": content}, 404)
    preview = call("POST", prefix + "import-preview", college, {"csv": content})
    body = {"csv": content, "checksum": preview["checksum"], "request_id": uuid4().hex}
    call("POST", prefix + "import", college, {**body, "csv": content + "x"}, 409)
    result = call("POST", prefix + "import", college, body)
    again = call("POST", prefix + "import", college, body)
    check(
        "Confirmed imports are atomic, permission-scoped and retry-safe",
        result["created"] == 2
        and not again["invitations"]
        and db.recruitment_students.count_documents({}) == 2,
    )
    preview_again = call("POST", prefix + "import-preview", college, {"csv": content})
    check(
        "Existing roster records are identified before reimport",
        preview_again["errors"] == 2,
    )
    invitation = db.recruitment_invitations.find_one(
        {"email": learner["email"], "kind": "college"}
    )
    call(
        "POST",
        "/recruitment/invitations/" + invitation["_id"] + "/accept",
        learner,
        {"consent": True, "share_with_employers": True},
    )
    student = db.recruitment_students.find_one({"email": learner["email"]})
    path = "/recruitment/students/" + student["_id"] + "/consent"
    call(
        "PUT",
        path,
        outsider,
        {"version": 0, "action": "update_sharing", "share_with_employers": False},
        404,
    )
    call(
        "PUT",
        path,
        learner,
        {"version": 0, "action": "update_sharing", "share_with_employers": False},
    )
    call(
        "PUT",
        path,
        learner,
        {"version": 0, "action": "withdraw", "confirmed": True},
        409,
    )
    db.recruitment_bookings.insert_one(
        {
            "_id": "synthetic-college-record",
            "org_id": company["_id"],
            "college_id": org_id,
            "college_consent": True,
            "candidate_user_id": learner["id"],
            "candidate_email": learner["email"],
            "status": "reviewed",
            "version": 0,
            "release_to_college": True,
            "created_at": datetime.now(timezone.utc),
        }
    )
    call("PUT", path, learner, {"version": 1, "action": "withdraw", "confirmed": True})
    row = db.recruitment_bookings.find_one({"_id": "synthetic-college-record"})
    check(
        "Learner withdrawal stops new referrals and revokes college interview sharing",
        not row["college_consent"]
        and row["status"] == "reviewed"
        and db.recruitment_students.find_one({"_id": student["_id"]})["status"]
        == "withdrawn",
    )
    # Do not expose this intentionally minimal test booking through normal views.
    db.recruitment_bookings.delete_one({"_id": row["_id"]})

    invitation = call(
        "POST",
        "/recruitment/organizations/" + company["_id"] + "/team-invitations",
        owner,
        {"email": teammate["email"], "role": "viewer"},
        201,
    )
    call(
        "POST",
        "/recruitment/invitations/" + invitation["id"] + "/accept",
        teammate,
        {"consent": True},
    )
    transfer_path = (
        "/recruitment/organizations/" + company["_id"] + "/ownership-transfer"
    )
    call(
        "POST",
        transfer_path,
        admin,
        {"recipient_email": teammate["email"], "current_password": PASSWORD},
        403,
    )
    call(
        "POST",
        transfer_path,
        owner,
        {"recipient_email": teammate["email"], "current_password": "incorrect"},
        400,
    )
    call(
        "POST",
        transfer_path,
        owner,
        {"recipient_email": teammate["email"], "current_password": PASSWORD},
    )
    row = call("GET", transfer_path, teammate)["transfer"]
    call(
        "POST",
        transfer_path + "/respond",
        owner,
        {"version": row["version"], "action": "accept", "current_password": PASSWORD},
        403,
    )
    call(
        "POST",
        transfer_path + "/respond",
        teammate,
        {"version": row["version"], "action": "accept", "current_password": PASSWORD},
    )
    call(
        "POST",
        transfer_path + "/respond",
        teammate,
        {"version": row["version"], "action": "accept", "current_password": PASSWORD},
        409,
    )
    check(
        "Ownership requires both actual owner and verified recipient, with replay protection",
        db.recruitment_memberships.find_one(
            {"_id": key(company["_id"], teammate["id"])}
        )["role"]
        == "owner"
        and db.recruitment_memberships.find_one(
            {"_id": key(company["_id"], owner["id"])}
        )["role"]
        == "recruiter",
    )

    partner = call(
        "POST",
        "/recruitment/organizations/" + company["_id"] + "/partnerships",
        teammate,
        {
            "partner_org_id": org_id,
            "message": "Please review this synthetic partnership request.",
        },
        201,
    )
    summary = call("GET", "/recruitment/action-summary", college)
    notes = call("GET", "/recruitment/notifications", college)
    check(
        "Requests create current-access alerts and next-step counts",
        any(
            item["label"] == "Partner replies" and item["count"] == 1
            for item in summary["actions"]
        )
        and any(
            "section=partners" in (item.get("path") or "") for item in notes["items"]
        ),
    )
    db.recruitment_partnerships.update_one(
        {"_id": partner["_id"]},
        {
            "$set": {
                "created_at": datetime.now(timezone.utc) - timedelta(days=10),
                "response_due_at": datetime.now(timezone.utc) - timedelta(days=3),
            }
        },
    )
    generate_reminders(db)
    before = db.recruitment_notifications.count_documents({"event": "request_reminder"})
    generate_reminders(db)
    check(
        "Overdue requests have guidance and reminders deduplicate",
        before == 1
        and db.recruitment_notifications.count_documents({"event": "request_reminder"})
        == before
        and call(
            "GET", "/recruitment/organizations/" + org_id + "/partnerships", college
        )["items"][0]["overdue"],
    )
    policy = call("GET", "/recruitment/workflow-policy", admin)
    values = {
        key: policy[key]
        for key in (
            "version",
            "response_days",
            "reminders_enabled",
            "reminder_after_hours",
            "reminder_repeat_hours",
        )
    }
    call("PUT", "/recruitment/workflow-policy", outsider, values, 403)
    call(
        "PUT",
        "/recruitment/workflow-policy",
        admin,
        {**values, "reminders_enabled": False},
    )
    call("PUT", "/recruitment/workflow-policy", admin, values, 409)
    check("Only admins change versioned reminder settings")
    call("GET", "/operations/status", outsider, status=403)
    check(
        "Liveness, transaction readiness and admin-only diagnostics work",
        call("GET", "/health")["status"] == "ok"
        and call("GET", "/ready")["status"] == "ready"
        and call("GET", "/operations/status", admin)["payments"]["live_enabled"]
        is False,
    )

    # MFA setup never touches the demo operator's real/tester account.
    secure = account("secure")
    old_headers = secure["headers"].copy()
    setup = call(
        "POST", "/auth/security/enroll", secure, {"current_password": PASSWORD}
    )
    call(
        "POST",
        "/auth/security/confirm",
        secure,
        {"current_password": PASSWORD, "code": "invalid"},
        400,
    )
    enabled = call(
        "POST",
        "/auth/security/confirm",
        secure,
        {"current_password": PASSWORD, "code": totp(setup["secret"])},
    )
    secure["headers"] = {"Authorization": "Bearer " + enabled["access_token"]}
    check(
        "MFA stores only encrypted seed and hashed recovery codes",
        setup["secret"] not in str(db.users.find_one({"_id": ObjectId(secure["id"])}))
        and enabled["recovery_codes"][0]
        not in str(db.users.find_one({"_id": ObjectId(secure["id"])})),
    )
    call("GET", "/auth/me", {"headers": old_headers}, status=401)
    challenge = call(
        "POST", "/auth/login", body={"email": secure["email"], "password": PASSWORD}
    )
    call(
        "GET",
        "/auth/me",
        {"headers": {"Authorization": "Bearer " + challenge["challenge_token"]}},
        status=401,
    )
    call(
        "POST",
        "/auth/security/verify",
        body={
            "challenge_token": challenge["challenge_token"],
            "code": totp(
                setup["secret"],
                db.users.find_one({"_id": ObjectId(secure["id"])})["mfa"]["last_step"],
            ),
        },
        status=400,
    )
    signed = call(
        "POST",
        "/auth/security/verify",
        body={
            "challenge_token": challenge["challenge_token"],
            "code": enabled["recovery_codes"][0],
        },
    )
    call(
        "POST",
        "/auth/security/verify",
        body={
            "challenge_token": challenge["challenge_token"],
            "code": enabled["recovery_codes"][1],
        },
        status=401,
    )
    secure["headers"] = {"Authorization": "Bearer " + signed["access_token"]}
    replacement = call(
        "POST",
        "/auth/security/recovery-codes",
        secure,
        {"current_password": PASSWORD, "code": enabled["recovery_codes"][1]},
    )
    secure["headers"] = {"Authorization": "Bearer " + replacement["access_token"]}
    check(
        "Challenge tokens cannot authorize API access; codes and challenges are one-use",
        len(replacement["recovery_codes"]) == 10,
    )
    os.environ["ADMIN_MFA_REQUIRED"] = "true"
    mandatory = call(
        "POST", "/auth/login", body={"email": admin["email"], "password": PASSWORD}
    )
    check(
        "Required admin MFA bootstraps only through restricted enrollment",
        mandatory["enrollment_required"] and not mandatory["access_token"],
    )
    call("GET", "/auth/me", admin, status=401)
    enrollment = call(
        "POST",
        "/auth/security/enroll",
        body={"challenge_token": mandatory["challenge_token"]},
    )
    secured_admin = call(
        "POST",
        "/auth/security/confirm",
        body={
            "challenge_token": mandatory["challenge_token"],
            "code": totp(enrollment["secret"]),
        },
    )
    admin["headers"] = {"Authorization": "Bearer " + secured_admin["access_token"]}
    call("GET", "/auth/me", admin)
    call(
        "POST",
        "/auth/security/disable",
        admin,
        {"current_password": PASSWORD, "code": secured_admin["recovery_codes"][0]},
        403,
    )
    check(
        "Mandatory admin setup completes with recovery and cannot disable enforcement"
    )
    os.environ["ADMIN_MFA_REQUIRED"] = "false"
    for _ in range(2):
        challenge = call(
            "POST", "/auth/login", body={"email": secure["email"], "password": PASSWORD}
        )
        for attempt in range(5):
            call(
                "POST",
                "/auth/security/verify",
                body={
                    "challenge_token": challenge["challenge_token"],
                    "code": "invalid",
                },
                status=400,
            )
    call(
        "POST",
        "/auth/login",
        body={"email": secure["email"], "password": PASSWORD},
        status=429,
    )
    check("Security attempt limits persist across new challenges")

    doomed = account("doomed")
    db.interview_sessions.insert_one(
        {
            "_id": ObjectId(),
            "user_id": doomed["id"],
            "secret": "SYNTHETIC PRIVATE ANSWER",
        }
    )
    db.resumes.insert_one(
        {"user_id": doomed["id"], "raw_text": "SYNTHETIC PRIVATE RESUME"}
    )
    request = call(
        "POST",
        "/policies/requests",
        doomed,
        {
            "kind": "deletion",
            "message": "Please delete this synthetic disposable account.",
        },
        201,
    )
    deletion_path = "/policies/requests/" + request["_id"]
    plan = call("GET", deletion_path + "/deletion-plan", doomed)
    call(
        "POST",
        deletion_path + "/execute-deletion",
        outsider,
        {
            "version": 0,
            "plan_hash": plan["plan_hash"],
            "narrative_reviewed": True,
            "retention_reason": "Synthetic operator retention review completed.",
        },
        403,
    )
    call(
        "POST",
        deletion_path + "/confirm-deletion",
        doomed,
        {
            "version": 0,
            "current_password": PASSWORD,
            "confirmation": "DELETE MY ACCOUNT",
        },
    )
    call("PUT", "/auth/profile", doomed, {"name": "Should be paused"}, 403)
    call(
        "PUT",
        deletion_path + "/retention-hold",
        admin,
        {
            "version": 1,
            "active": True,
            "reason": "Synthetic dispute hold requiring review.",
        },
    )
    check(
        "User-confirmed deletion pauses new activity and respects explicit holds",
        len(call("GET", deletion_path + "/deletion-plan", admin)["blockers"]) == 1,
    )
    call(
        "PUT",
        deletion_path + "/retention-hold",
        admin,
        {
            "version": 2,
            "active": False,
            "reason": "Synthetic hold was reviewed and released.",
        },
    )
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "backup.isbackup"
        journal = Path(folder) / "erasures.isjournal"
        backup(db, file)
        plan = call("GET", deletion_path + "/deletion-plan", admin)
        body = {
            "version": 3,
            "plan_hash": plan["plan_hash"],
            "narrative_reviewed": True,
            "retention_reason": "Synthetic review: no retained hiring or financial evidence for this account.",
        }
        call("POST", deletion_path + "/execute-deletion", admin, body)
        call("POST", deletion_path + "/execute-deletion", admin, body)
        check(
            "Deletion removes private records, credentials and account access",
            not db.users.find_one({"_id": ObjectId(doomed["id"])})
            and not db.resumes.find_one({"user_id": doomed["id"]})
            and not db.interview_sessions.find_one({"user_id": doomed["id"]}),
        )
        call(
            "POST",
            "/auth/login",
            body={"email": doomed["email"], "password": PASSWORD},
            status=401,
        )
        from app.erasure import reconcile_recent_erasures

        db.resumes.insert_one(
            {"user_id": doomed["id"], "raw_text": "SYNTHETIC LATE IN-FLIGHT WRITE"}
        )
        reconcile_recent_erasures(db)
        check(
            "Erasure reconciliation removes late in-flight private writes",
            not db.resumes.find_one({"user_id": doomed["id"]}),
        )
        export_erasures(db, journal)
        target = db.client[RESTORE].with_options(
            codec_options=CodecOptions(tz_aware=True)
        )
        restored = restore(target, file, journal)
        check(
            "Encrypted restore preserves indexes, revokes old sessions and reapplies later deletions",
            restored["erasures_applied"] == 1
            and not target.users.find_one({"_id": ObjectId(doomed["id"])})
            and not target.resumes.find_one({"user_id": doomed["id"]})
            and target.users.find_one({"_id": ObjectId(owner["id"])})["token_version"]
            > db.users.find_one({"_id": ObjectId(owner["id"])})["token_version"]
            and "email_1" in target.users.index_information(),
        )
        try:
            restore(target, file, journal)
            raise AssertionError("Nonempty restore should fail")
        except ValueError:
            pass
        try:
            restore(db, file, journal)
            raise AssertionError("Ordinary target should fail")
        except ValueError:
            pass
        check("Restore refuses nonempty or ordinary database targets")
    print(f"ALL {len(checks)} RELEASE ACCEPTANCE GROUPS PASSED", flush=True)


if __name__ == "__main__":
    from app.database import init_db, db

    try:
        init_db()
        with TestClient(main.app) as client:
            run(client, db.with_options(codec_options=CodecOptions(tz_aware=True)))
    finally:
        cleanup = MongoClient(URI, serverSelectionTimeoutMS=5000)
        for name in (DATABASE, RESTORE):
            cleanup.drop_database(name)
        cleanup.close()
