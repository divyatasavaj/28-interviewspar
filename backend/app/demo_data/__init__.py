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
DEMO_PASSWORD = "Practice123"
DEMO_CREDENTIALS_VERSION = 2
ACCOUNTS = {
    "student": {"name": "Arjun Mehta", "email": "student@example.com", "path": "/dashboard"},
    "candidate": {"name": "Aditi Shah", "email": "candidate@example.com", "path": "/dashboard"},
    "interviewer": {"name": "Rohan Desai", "email": "interviewer@example.com", "path": "/recruitment?view=professional"},
    "company": {"name": "Priya Kapoor", "email": "company@example.com", "path": "/recruitment?view=organizations"},
    "college": {"name": "Neha Patel", "email": "college@example.com", "path": "/recruitment?view=organizations"},
    "admin": {"name": "Karan Shah", "email": "admin@example.com", "path": "/recruitment?view=admin"},
    "teammate": {"name": "Vikram Rao", "email": "viewer@example.com", "path": "/recruitment?view=organizations"},
    "unverified": {"name": "Rahul Verma", "email": "unverified@example.com", "path": "/account?tab=profile"},
    "expert_pending": {"name": "Sneha Iyer", "email": "pending@example.com", "path": "/recruitment?view=professional"},
}


def ensure_demo_database(db):
    """Never insert public demo logins or reset an ordinary application database."""
    if not re.fullmatch(r"interviewspar_demo(?:_[a-z0-9_]{1,60})?", db.name):
        raise ValueError("Demo data requires a dedicated interviewspar_demo database (or a suffixed test copy).")


def seed_demo(db, reset=False, now=None, fixtures_dir=None, refresh_logins=False, include_edge_cases=False):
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
        from app.demo_data.credentials import refresh_demo_logins
        existing = refresh_demo_logins(db, existing, stamp, repair=refresh_logins)
        from app.demo_data.workflows import upgrade_demo_workflows
        existing = upgrade_demo_workflows(db, existing, stamp)
        from app.demo_data.presentation import upgrade_demo_presentation
        existing = upgrade_demo_presentation(db, existing, stamp)
        from app.demo_data.allocations import upgrade_demo_allocations
        existing = upgrade_demo_allocations(db, existing, stamp)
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
    recruitment = seed_recruitment(db, users, stamp, include_edge_cases=include_edge_cases)
    requests = [
        {"_id": "demo-private-access", "user_id": str(users["student"]["_id"]), "kind": "access",
         "message": "Please share a copy of my saved interview records.",
         "status": "pending", "version": 0, "created_at": stamp - timedelta(hours=2), "history": []},
        {"_id": "demo-private-correction", "user_id": str(users["candidate"]["_id"]), "kind": "correction",
         "message": "Please correct the graduation year in my profile to 2027.", "status": "resolved", "version": 1,
         "created_at": stamp - timedelta(days=2), "updated_at": stamp - timedelta(days=1),
         "response": "Your graduation year has been reviewed and corrected.",
         "history": [{"status": "resolved", "response": "The profile correction is complete.",
                      "at": stamp - timedelta(days=1), "reviewer_id": str(users["admin"]["_id"])}]},
    ]
    db.privacy_requests.insert_many([{**row, "demo_seed": DEMO_SEED} for row in requests])
    from app.demo_data.credentials import issue_demo_links
    links = issue_demo_links(db, users["unverified"], hashed, stamp)
    manifest = {"_id": DEMO_SEED, "demo_seed": DEMO_SEED, "status": "ready", "created_at": stamp,
                "database": db.name, "password": DEMO_PASSWORD, "credentials_version": DEMO_CREDENTIALS_VERSION,
                "accounts": {role: {**account, "id": str(users[role]["_id"])} for role, account in ACCOUNTS.items()},
                "practice": practice, "recruitment": recruitment, "account_links": links,
                "presentation_version": 1, "sample_pack": "edge-cases" if include_edge_cases else "client-story",
                "notice": "Fictional people, companies and colleges for local product review. Coaching and financial records are examples; no real emails, calls, AI reviews or payments."}
    db.demo_seed_manifests.replace_one({"_id": DEMO_SEED}, manifest)
    from app.demo_data.workflows import upgrade_demo_workflows
    manifest = upgrade_demo_workflows(db, manifest, stamp)
    from app.demo_data.allocations import upgrade_demo_allocations
    manifest = upgrade_demo_allocations(db, manifest, stamp, fresh=True)
    if fixtures_dir is not None:
        write_demo_files(manifest, fixtures_dir)
    return manifest


def write_demo_files(manifest, directory):
    from app.demo_data.practice import JOB_DESCRIPTION, write_resume_fixture
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    write_resume_fixture(folder)
    write_resume_fixture(folder, name="Aditi Shah", email="candidate@example.com", filename="Aditi_Shah_Resume.docx")
    (folder / "Backend_Developer_Job_Description.txt").write_text(JOB_DESCRIPTION, encoding="utf8")
    (folder / "Candidate_Invitations.csv").write_text(
        'name,email,round\nMeera Joshi,meera.joshi@example.com,Technical interview\nDev Patel,dev.patel@example.com,Technical interview\n', encoding="utf8")
    path = folder / "accounts.json"
    path.write_text(json.dumps(manifest, default=str, indent=2), encoding="utf8")
    path.chmod(0o600)
    return path
