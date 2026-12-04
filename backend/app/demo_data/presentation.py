"""Preserve local test work while upgrading untouched sample labels and snapshots."""
from copy import deepcopy

from bson import ObjectId

PRESENTATION_VERSION = 1
LEGACY_NAMES = {
    "student": "Demo Student", "candidate": "Demo Candidate", "interviewer": "Demo Interviewer",
    "company": "Demo Company Owner", "college": "Demo College Coordinator", "admin": "Demo Platform Admin",
    "teammate": "Demo Company Viewer", "unverified": "Demo Unverified Account", "expert_pending": "Demo Pending Interviewer",
}
# Whole-field matches only. Never remove a prefix from a user's own text or
# alter identifiers, booking dates, workflow state, permissions or finance.
LEGACY_LABELS = {
    "DEMO Aster Hiring": "Nexa Technologies",
    "DEMO Aster Company — fictional": "Nexa Technologies (fictional)",
    "DEMO Horizon College": "Riverdale Institute of Technology",
    "DEMO Horizon College — fictional": "Riverdale Institute of Technology (fictional)",
    "DEMO Backend Engineer": "Junior Backend Developer",
    "DEMO Frontend Developer": "Frontend Developer", "DEMO QA Engineer": "QA Engineer",
    "DEMO address, Ahmedabad, India": "Prahlad Nagar, Ahmedabad, Gujarat, India",
    "DEMO campus address, Gujarat, India": "University Road, Ahmedabad, Gujarat, India",
    "DEMO Early-career backend rubric": "Junior backend evaluation",
    "demo early-career backend rubric": "junior backend evaluation",
    "DEMO Technical interviewer engagement": "Backend technical interviewer",
    "demo technical interviewer engagement": "backend technical interviewer",
    "DEMO Verified technical interviewer": "Senior Backend Engineer · Python and APIs",
    "DEMO Interviewer awaiting verification": "Software Engineer · verification in progress",
    "DEMO Coding practice": "Coding practice", "DEMO Backend practice": "Backend practice",
    "DEMO Behavioral practice": "Behavioral practice", "DEMO Junior Backend Developer": "Junior Backend Developer",
    "DEMO Embedded Systems Engineer": "Embedded Systems Engineer",
    "DEMO interview confirmed": "Interview confirmed",
    "DEMO released feedback available": "Your feedback is ready",
    "DEMO assignment waiting for acceptance": "Interview assignment awaiting your reply",
    "DEMO evaluation correction requested": "Please update the interview evaluation",
    "DEMO company feedback shared": "Your interview feedback is ready",
    "DEMO consented placement feedback shared": "Student interview feedback shared",
    "DEMO evaluation ready for company review": "Interview evaluation ready to review",
}


def replace_labels(value, mapping):
    if isinstance(value, str):
        return mapping.get(value, value)
    if isinstance(value, dict):
        return {field: replace_labels(item, mapping) for field, item in value.items()}
    if isinstance(value, list):
        return [replace_labels(item, mapping) for item in value]
    return value


def upgrade_demo_presentation(db, manifest, stamp):
    from app.demo_data import ACCOUNTS, DEMO_SEED, ensure_demo_database
    from app.demo_data.recruitment import ROUND_LABELS

    ensure_demo_database(db)
    if (manifest.get("_id") != DEMO_SEED or manifest.get("demo_seed") != DEMO_SEED
            or manifest.get("status") != "ready" or manifest.get("database") != db.name):
        raise ValueError("Sample label upgrade requires this database's ready ownership marker.")
    if manifest.get("presentation_version", 0) >= PRESENTATION_VERSION:
        return manifest
    # Incomplete/older packs are left alone rather than guessed at or adopted.
    if not (manifest.get("recruitment") or {}).get("company_id"):
        return manifest
    mapping = {**LEGACY_LABELS, **{old: ACCOUNTS[role]["name"] for role, old in LEGACY_NAMES.items()}}
    for slug, label in ROUND_LABELS.items():
        mapping["DEMO " + slug.replace("-", " ")] = label
        mapping["demo " + slug.replace("-", " ")] = label.casefold()
    with db.client.start_session() as session:
        with session.start_transaction():
            current = db.demo_seed_manifests.find_one({"_id": DEMO_SEED}, session=session)
            if current != manifest:
                raise ValueError("Sample setup changed; retry after the other setup finishes.")
            people = {}
            for role in ACCOUNTS:
                identifier = current.get("accounts", {}).get(role, {}).get("id", "")
                if not ObjectId.is_valid(identifier):
                    raise ValueError("A sample account reference is missing; label upgrade refused.")
                user = db.users.find_one({"_id": ObjectId(identifier)}, session=session)
                if not user or user.get("demo_seed") != DEMO_SEED or user.get("demo_role") != role:
                    raise ValueError("A sample account is missing its ownership marker; label upgrade refused.")
                people[role] = user
            changes = []
            for name in db.list_collection_names():
                if name == "demo_seed_manifests":
                    continue
                for row in db[name].find({"demo_seed": DEMO_SEED}, session=session):
                    changed = replace_labels(row, mapping)
                    if changed != row:
                        changes.append((name, row["_id"], changed))
            for name, identifier, changed in changes:
                db[name].replace_one({"_id": identifier, "demo_seed": DEMO_SEED}, changed, session=session)
            updated = replace_labels(deepcopy(current), mapping)
            # Reflect edited account names in the account handoff as well.
            for role, user in people.items():
                updated["accounts"][role]["name"] = mapping.get(user.get("name"), user.get("name"))
            updated.update(presentation_version=PRESENTATION_VERSION, presentation_updated_at=stamp)
            db.demo_seed_manifests.replace_one({"_id": DEMO_SEED}, updated, session=session)
            return updated
