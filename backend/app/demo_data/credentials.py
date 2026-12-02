"""Versioned credentials for owned demo records, never ordinary user accounts."""
from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from bson import ObjectId


def issue_demo_links(db, user, hashed, stamp, session=None):
    links = {}
    for purpose in ("verify", "reset"):
        token = token_urlsafe(32)
        value = {"hash": sha256(token.encode()).hexdigest(), "sent": stamp,
                 "expires": stamp + timedelta(hours=24),
                 "password_version": hashed if purpose == "reset" else None}
        db.users.update_one({"_id": user["_id"]}, {"$set": {"email_links." + purpose: value}}, session=session)
        links[purpose] = {"path": ("/verify-email" if purpose == "verify" else "/reset-password") + "#token=" + token,
                          "expires_at": value["expires"].isoformat(), "email": user["email"]}
    return links


def _replace_emails(value, mapping):
    if isinstance(value, str):
        return mapping.get(value, value)
    if isinstance(value, dict):
        return {key: _replace_emails(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_emails(item, mapping) for item in value]
    return value


def refresh_demo_logins(db, manifest, stamp, repair=False):
    from app.auth import hash_password
    from app.demo_data import ACCOUNTS, DEMO_CREDENTIALS_VERSION, DEMO_PASSWORD, DEMO_SEED, ensure_demo_database

    ensure_demo_database(db)
    if (manifest.get("_id") != DEMO_SEED or manifest.get("demo_seed") != DEMO_SEED
            or manifest.get("status") != "ready" or manifest.get("database") != db.name):
        raise ValueError("Login repair requires this database's complete demo ownership marker.")
    if manifest.get("credentials_version", 1) >= DEMO_CREDENTIALS_VERSION and not repair:
        return manifest

    # All email changes, references, password resets and marker updates commit
    # together. A duplicate key or an interrupted process rolls everything back.
    with db.client.start_session() as session:
        with session.start_transaction():
            current = db.demo_seed_manifests.find_one({"_id": DEMO_SEED}, session=session)
            if current != manifest:
                raise ValueError("Demo setup changed. Retry after the other setup has finished.")
            users, mapping = {}, {}
            for role, account in ACCOUNTS.items():
                identifier = manifest.get("accounts", {}).get(role, {}).get("id", "")
                if not ObjectId.is_valid(identifier):
                    raise ValueError("A demo account ownership reference is missing; login repair refused.")
                user = db.users.find_one({"_id": ObjectId(identifier)}, session=session)
                if not user or user.get("demo_seed") != DEMO_SEED or user.get("demo_role") != role:
                    raise ValueError("An account is missing its demo ownership marker; login repair refused.")
                collision = db.users.find_one({"email": account["email"]}, session=session)
                if collision and collision["_id"] != user["_id"]:
                    raise ValueError("A simple demo email already belongs to another account; nothing was changed.")
                users[role] = user
                for email in (user["email"], manifest["accounts"][role]["email"]):
                    mapping[email] = account["email"]

            # Preflight all users before changing any records. Never rewrite
            # unmarked records, substrings, identifiers, or user-created text.
            changes = []
            for name in db.list_collection_names():
                if name in {"users", "demo_seed_manifests"}:
                    continue
                for row in db[name].find({"demo_seed": DEMO_SEED}, session=session):
                    changed = _replace_emails(row, mapping)
                    if changed != row:
                        changes.append((name, row["_id"], changed))
            hashed = hash_password(DEMO_PASSWORD)
            for name, identifier, changed in changes:
                db[name].replace_one({"_id": identifier, "demo_seed": DEMO_SEED}, changed, session=session)
            for role, user in users.items():
                updates = {"email": ACCOUNTS[role]["email"], "hashed_password": hashed, "email_links": {}}
                if repair and role in {"student", "company", "interviewer", "candidate", "college", "admin"}:
                    updates["email_verified"] = True
                db.users.update_one({"_id": user["_id"], "demo_seed": DEMO_SEED, "demo_role": role},
                                    {"$set": updates, "$inc": {"token_version": 1}}, session=session)
            unverified = {**users["unverified"], "email": ACCOUNTS["unverified"]["email"]}
            updated = _replace_emails(deepcopy(manifest), mapping)
            updated.update(password=DEMO_PASSWORD, credentials_version=DEMO_CREDENTIALS_VERSION,
                           credentials_updated_at=stamp,
                           account_links=issue_demo_links(db, unverified, hashed, stamp, session=session))
            updated["accounts"] = {role: {**account, "id": str(users[role]["_id"])} for role, account in ACCOUNTS.items()}
            db.demo_seed_manifests.replace_one({"_id": DEMO_SEED}, updated, session=session)
            return updated
