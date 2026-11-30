"""Explicit, repeatable synthetic data for a dedicated verification workspace."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from secrets import token_urlsafe

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

DEMO_SEED = "interviewspar_demo_v1"
DEMO_DATABASE = "interviewspar_demo"
DEMO_MONGODB_URL = "mongodb://127.0.0.1:27037/?replicaSet=interviewspar_demo"
DEMO_PASSWORD = "DemoPass@123"
ACCOUNTS = {
    "student": {"name": "Demo Student", "email": "demo.student@example.com", "path": "/dashboard"},
    "candidate": {"name": "Demo Candidate", "email": "demo.candidate@example.com", "path": "/recruitment?view=inbox"},
    "interviewer": {"name": "Demo Interviewer", "email": "demo.interviewer@example.com", "path": "/recruitment?view=professional"},
    "company": {"name": "Demo Company Owner", "email": "demo.company@example.com", "path": "/recruitment?view=organizations"},
    "college": {"name": "Demo College Coordinator", "email": "demo.college@example.com", "path": "/recruitment?view=organizations"},
    "admin": {"name": "Demo Platform Admin", "email": "demo.admin@example.com", "path": "/recruitment?view=admin"},
    "teammate": {"name": "Demo Company Viewer", "email": "demo.teammate@example.com", "path": "/recruitment?view=organizations"},
    "unverified": {"name": "Demo Unverified Account", "email": "demo.unverified@example.com", "path": "/account?tab=profile"},
    "expert_pending": {"name": "Demo Pending Interviewer", "email": "demo.pending-interviewer@example.com", "path": "/recruitment?view=professional"},
}


def ensure_demo_database(db):
    """Never insert public demo logins or reset an ordinary application database."""
    if not re.fullmatch(r"interviewspar_demo(?:_[a-z0-9_]{1,60})?", db.name):
        raise ValueError("Demo data requires a dedicated interviewspar_demo database (or a suffixed test copy).")


def seed_demo(db, reset=False, now=None, fixtures_dir=None):
    ensure_demo_database(db)
    stamp = now or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        raise ValueError("Use a timezone-aware seed date.")
    existing = db.demo_seed_manifests.find_one({"_id": DEMO_SEED})
    collections = db.list_collection_names()
    populated = any(db[name].find_one({}, {"_id": 1}) is not None for name in collections)
    if reset:
        if populated and not existing:
            raise ValueError("This database has no demo ownership marker; reset refused.")
        # The explicit reset restores the whole marked demo workspace, including
        # changes/new attempts made through its UI. Ordinary databases are never
        # eligible, and an unmarked nonempty database cannot be adopted or reset.
        for name in collections:
            db[name].delete_many({})
        existing = None
        populated = False
    if existing:
        if existing.get("status") != "ready":
            raise ValueError("Demo setup was interrupted. Use --reset-data to rebuild this dedicated demo workspace.")
        if fixtures_dir is not None:
            write_demo_files(existing, fixtures_dir)
        return existing
    if populated:
        raise ValueError("This database is not empty and has no demo ownership marker. Choose a new demo database.")
    try:
        db.demo_seed_manifests.insert_one({"_id": DEMO_SEED, "status": "building", "created_at": stamp, "demo_seed": DEMO_SEED})
    except DuplicateKeyError as error:
        raise ValueError("Another demo setup is running; wait for it to finish.") from error

    # Imports stay inside the explicit seed action; importing the guard does not
    # open the ordinary application database or require production credentials.
    from app.auth import hash_password
    from app.policies import TERMS_VERSION, PRIVACY_VERSION
    from app.demo_data.practice import seed_practice
    from app.demo_data.recruitment import seed_recruitment

    hashed = hash_password(DEMO_PASSWORD)
    prefix = f"{int(stamp.timestamp()):08x}"
    generation = token_urlsafe(16)
    users = {}
    for role, account in ACCOUNTS.items():
        user = {"_id": ObjectId(prefix + sha256((DEMO_SEED + generation + role).encode()).hexdigest()[:16]),
                "name": account["name"], "email": account["email"], "hashed_password": hashed,
                "email_verified": role != "unverified", "token_version": 0,
                "recruitment_admin": role == "admin", "recruitment_email_updates": False,
                "target_role": "Backend Developer", "experience_level": "junior", "resume": None,
                "policy_acceptance": {"terms_version": TERMS_VERSION, "privacy_version": PRIVACY_VERSION,
                                      "accepted_at": stamp, "source": "demo-seed-not-a-real-person"},
                "demo_seed": DEMO_SEED, "demo_role": role, "created_at": stamp}
        db.users.insert_one(user)
        users[role] = user
    practice = seed_practice(db, users, stamp)
    recruitment = seed_recruitment(db, users, stamp)
    requests = [
        {"_id": "demo-private-access", "user_id": str(users["student"]["_id"]), "kind": "access",
         "message": "DEMO: Please explain which saved interview records this fictional account contains.",
         "status": "pending", "version": 0, "created_at": stamp - timedelta(hours=2), "history": []},
        {"_id": "demo-private-correction", "user_id": str(users["candidate"]["_id"]), "kind": "correction",
         "message": "DEMO: Please review this fictional profile correction request.", "status": "resolved", "version": 1,
         "created_at": stamp - timedelta(days=2), "updated_at": stamp - timedelta(days=1),
         "response": "DEMO: The requested fictional profile correction has been reviewed.",
         "history": [{"status": "resolved", "response": "DEMO: Sample operator response only.",
                      "at": stamp - timedelta(days=1), "reviewer_id": str(users["admin"]["_id"])}]},
    ]
    db.privacy_requests.insert_many([{**row, "demo_seed": DEMO_SEED} for row in requests])
    links = {}
    for purpose in ("verify", "reset"):
        token = token_urlsafe(32)
        user = users["unverified"]
        value = {"hash": sha256(token.encode()).hexdigest(), "sent": stamp,
                 "expires": stamp + timedelta(hours=24),
                 "password_version": hashed if purpose == "reset" else None}
        db.users.update_one({"_id": user["_id"]}, {"$set": {"email_links." + purpose: value}})
        links[purpose] = {"path": ("/verify-email" if purpose == "verify" else "/reset-password") + "#token=" + token,
                          "expires_at": value["expires"].isoformat(), "email": user["email"]}
    manifest = {"_id": DEMO_SEED, "demo_seed": DEMO_SEED, "status": "ready", "created_at": stamp,
                "database": db.name, "password": DEMO_PASSWORD,
                "accounts": {role: {**account, "id": str(users[role]["_id"])} for role, account in ACCOUNTS.items()},
                "practice": practice, "recruitment": recruitment, "account_links": links,
                "notice": "DEMO: Fictional people, coaching examples and financial test records. No real emails, calls, AI reviews or payments."}
    db.demo_seed_manifests.replace_one({"_id": DEMO_SEED}, manifest)
    if fixtures_dir is not None:
        write_demo_files(manifest, fixtures_dir)
    return manifest


def write_demo_files(manifest, directory):
    from app.demo_data.practice import JOB_DESCRIPTION, write_resume_fixture
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    write_resume_fixture(folder)
    (folder / "Demo_Job_Description.txt").write_text(JOB_DESCRIPTION, encoding="utf8")
    (folder / "Demo_Candidates.csv").write_text(
        'name,email,round\nDemo Import One,demo.import-one@example.com,Technical round\nDemo Import Two,demo.import-two@example.com,Technical round\n', encoding="utf8")
    path = folder / "accounts.json"
    path.write_text(json.dumps(manifest, default=str, indent=2), encoding="utf8")
    path.chmod(0o600)
    return path
