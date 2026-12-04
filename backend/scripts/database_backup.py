"""Encrypted snapshot backup and isolated restore. No in-place database overwrite."""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import secrets
import sys
from urllib.parse import urlsplit

from bson import json_util
from bson.codec_options import CodecOptions
from cryptography.fernet import Fernet, InvalidToken
from pymongo import IndexModel, MongoClient
from pymongo.read_concern import ReadConcern

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
MAX_BYTES = 64 * 1024 * 1024
MAGIC = b"INTERVIEWSPAR_BACKUP_1\n"


def encryption():
    value = os.getenv("BACKUP_ENCRYPTION_KEY")
    if not value:
        raise ValueError(
            "Set BACKUP_ENCRYPTION_KEY using a separately stored Fernet key."
        )
    return Fernet(value.encode())


def write_archive(path, value):
    raw = json_util.dumps(value, json_options=json_util.CANONICAL_JSON_OPTIONS).encode()
    if len(raw) > MAX_BYTES:
        raise ValueError(
            "Snapshot exceeds the 64 MB small-installation limit. Use the documented managed snapshot workflow."
        )
    encrypted = encryption().encrypt(raw)
    destination = Path(path)
    # Exclusive create protects existing backups; permissions protect local copies.
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(MAGIC + encrypted)
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def read_archive(path):
    if Path(path).stat().st_size > MAX_BYTES * 2:
        raise ValueError("Archive exceeds the restore size limit.")
    raw = Path(path).read_bytes()
    if not raw.startswith(MAGIC):
        raise ValueError("Unknown archive format.")
    try:
        data = encryption().decrypt(raw[len(MAGIC) :])
    except InvalidToken:
        raise ValueError(
            "Backup key is incorrect or the archive was changed."
        ) from None
    if len(data) > MAX_BYTES:
        raise ValueError("Archive exceeds the restore size limit.")
    return json_util.loads(data)


def backup(db, path):
    names = sorted(
        name for name in db.list_collection_names() if not name.startswith("system.")
    )
    indexes = {name: list(db[name].list_indexes()) for name in names}

    def snapshot(session):
        collections = {}
        size = 0
        for name in names:
            rows = []
            cursor = db[name].find({}, session=session).batch_size(16)
            try:
                for row in cursor:
                    size += len(
                        json_util.dumps(
                            row, json_options=json_util.CANONICAL_JSON_OPTIONS
                        ).encode()
                    )
                    if size > MAX_BYTES:
                        raise ValueError(
                            "Snapshot exceeds 64 MB. Use a managed database snapshot for larger installations."
                        )
                    rows.append(row)
            finally:
                cursor.close()
            collections[name] = rows
        return collections

    with db.client.start_session() as session:
        collections = session.with_transaction(
            snapshot, read_concern=ReadConcern("snapshot")
        )
    stamp = datetime.now(timezone.utc)
    value = {
        "format": 1,
        "kind": "snapshot",
        "database": db.name,
        "created_at": stamp,
        "collections": collections,
        "indexes": indexes,
    }
    write_archive(path, value)
    db.operations_runs.insert_one(
        {
            "kind": "backup",
            "completed_at": stamp,
            "collections": len(collections),
            "records": sum(map(len, collections.values())),
        }
    )
    return {
        "collections": len(collections),
        "records": sum(map(len, collections.values())),
    }


def export_erasures(db, path):
    write_archive(
        path,
        {
            "format": 1,
            "kind": "erasures",
            "database": db.name,
            "created_at": datetime.now(timezone.utc),
            "erasures": list(db.account_erasures.find({})),
        },
    )


def restore(db, path, erasures_path):
    if not re.fullmatch(r"interviewspar_restore_[a-zA-Z0-9_]{1,36}", db.name):
        raise ValueError("Restore only to a new interviewspar_restore_* database.")
    if db.list_collection_names():
        raise ValueError(
            "Restore target must be empty. No existing data will be overwritten."
        )
    snapshot, journal = read_archive(path), read_archive(erasures_path)
    if (
        snapshot.get("format") != 1
        or snapshot.get("kind") != "snapshot"
        or journal.get("kind") != "erasures"
        or snapshot.get("database") != journal.get("database")
    ):
        raise ValueError(
            "Snapshot and erasure journal must use the same source and supported format."
        )
    if journal["created_at"] < snapshot["created_at"]:
        raise ValueError(
            "Export the latest erasure journal after this backup was made."
        )
    # Validate names and document counts before any target mutation.
    collections = snapshot["collections"]
    if not isinstance(collections, dict) or any(
        not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name) or not isinstance(rows, list)
        for name, rows in collections.items()
    ):
        raise ValueError("Invalid collection manifest.")
    for name, rows in collections.items():
        db.create_collection(name)
        if rows:
            db[name].insert_many(rows)
        if db[name].count_documents({}) != len(rows):
            raise ValueError("Restored record count does not match the manifest.")
    from app.erasure import erase_private_data, redact_retained
    from bson import ObjectId

    for entry in journal["erasures"]:
        uid = entry["_id"]
        user = db.users.find_one({"_id": ObjectId(uid)})
        erase_private_data(db, uid)
        redact_retained(
            db, uid, user["email"] if user else "deleted+" + uid + "@example.invalid"
        )
        db.privacy_requests.update_many(
            {"user_id": uid},
            {
                "$set": {
                    "message": "Account holder data removed",
                    "history": [],
                    "response": "Account removed under retained erasure record.",
                }
            },
        )
        if user:
            db.users.delete_one({"_id": user["_id"]})
        db.account_erasures.replace_one({"_id": uid}, entry, upsert=True)
    # Never revive valid sessions or invitation/reset links from an old snapshot.
    db.users.update_many(
        {},
        {
            # A small increment can match a session issued after this snapshot.
            # Select a fresh generation in MongoDB's signed-64-bit-safe range.
            "$set": {"token_version": (1 << 60) | secrets.randbits(60)},
            "$unset": {"email_links": "", "mfa_pending": ""},
        },
    )
    db.auth_challenges.delete_many({})
    db.recruitment_invitations.update_many(
        {"status": "pending"},
        {"$set": {"status": "revoked"}, "$unset": {"token_hash": ""}},
    )
    allowed = {
        "name",
        "unique",
        "sparse",
        "partialFilterExpression",
        "expireAfterSeconds",
        "collation",
        "wildcardProjection",
        "hidden",
    }
    for name, definitions in snapshot.get("indexes", {}).items():
        for index in definitions:
            if index.get("name") == "_id_":
                continue
            db[name].create_indexes(
                [
                    IndexModel(
                        list(index["key"].items()),
                        **{k: v for k, v in index.items() if k in allowed},
                    )
                ]
            )
    return {
        "collections": len(collections),
        "erasures_applied": len(journal["erasures"]),
        "status": "restored_in_isolation",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "export-erasures", "restore"])
    parser.add_argument("--uri", default=os.getenv("BACKUP_MONGODB_URL"))
    parser.add_argument("--database", required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--erasures-file")
    args = parser.parse_args()
    try:
        if not args.uri:
            raise ValueError(
                "Supply BACKUP_MONGODB_URL or --uri for the intended database."
            )
        if args.action == "restore" and (
            urlsplit(args.uri).hostname not in {"localhost", "127.0.0.1", "::1"}
            or not args.erasures_file
        ):
            raise ValueError(
                "Restore requires a loopback MongoDB target and --erasures-file with the latest journal."
            )
        with MongoClient(args.uri, serverSelectionTimeoutMS=5000) as client:
            db = client[args.database].with_options(
                codec_options=CodecOptions(tz_aware=True)
            )
            if args.action == "backup":
                print(backup(db, args.file))
            elif args.action == "export-erasures":
                export_erasures(db, args.file)
                print("Encrypted erasure journal exported.")
            else:
                print(restore(db, args.file, args.erasures_file))
    except Exception as error:
        # Avoid printing connection exceptions containing database credentials.
        print(
            str(error)
            if isinstance(error, ValueError)
            else "Operation failed. Check database access and the intended files; no secrets are printed.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
