"""In-memory races and restore-generation regressions; no MongoDB connection."""

import copy
import os
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "synthetic-security-race-test-secret")
os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/unit")

from bson import BSON, ObjectId, json_util
from cryptography.fernet import Fernet
from fastapi import HTTPException
from app.auth import create_access_token, decode_token, hash_password
from app.routes import account_security as security
from app.routes.auth import require_user
from scripts.database_backup import backup, restore


def assign(row, dotted, value):
    fields = dotted.split(".")
    for field in fields[:-1]:
        row = row.setdefault(field, {})
    row[fields[-1]] = copy.deepcopy(value)


def remove(row, dotted):
    fields = dotted.split(".")
    for field in fields[:-1]:
        row = row.get(field, {})
    row.pop(fields[-1], None)


class Collection:
    def __init__(self, rows=None):
        self.rows = copy.deepcopy(rows or [])
        self.mutations = 0

    def find_one(self, query, **_options):
        return next(
            (
                copy.deepcopy(row)
                for row in self.rows
                if all(row.get(k) == v for k, v in query.items())
            ),
            None,
        )

    def insert_many(self, rows):
        self.rows.extend(copy.deepcopy(rows))

    def count_documents(self, query):
        return sum(all(row.get(k) == v for k, v in query.items()) for row in self.rows)

    def update_many(self, query, changes, **_options):
        matched = 0
        for row in self.rows:
            if not all(row.get(k) == v for k, v in query.items()):
                continue
            matched += 1
            self.mutations += 1
            for dotted, value in changes.get("$set", {}).items():
                assign(row, dotted, value)
            for dotted in changes.get("$unset", {}):
                remove(row, dotted)
            for field, value in changes.get("$inc", {}).items():
                row[field] = row.get(field, 0) + value
        return SimpleNamespace(modified_count=matched)

    update_one = update_many

    def delete_many(self, query):
        self.rows = [
            row
            for row in self.rows
            if not all(row.get(k) == v for k, v in query.items())
        ]


class Database:
    name = "interviewspar_restore_race_test"

    def __init__(self, rows=None):
        self.collections = {}
        if rows is not None:
            self.collections["users"] = Collection(rows)

    def __getitem__(self, name):
        return self.collections.setdefault(name, Collection())

    def __getattr__(self, name):
        return self[name]

    def list_collection_names(self):
        return list(self.collections)

    def create_collection(self, name):
        if name in self.collections:
            raise AssertionError("Collection already exists")
        self.collections[name] = Collection()


class SecurityMutationRaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = "SyntheticRacePassword123"
        cls.original_hash = hash_password(cls.password)
        cls.changed_hash = hash_password("ChangedSyntheticPassword456")
        cls.key = Fernet.generate_key().decode()

    def actor(self):
        return {
            "_id": ObjectId(),
            "email": "race@example.com",
            "name": "Synthetic account",
            "hashed_password": self.original_hash,
            "token_version": 4,
            "recruitment_admin": False,
        }

    def invoke(self, operation, initial, current, mutate_policy=None):
        db = Database([current])

        def transaction(_db, callback):
            if mutate_policy:
                mutate_policy()
            return callback(None)

        with (
            patch.object(security, "transact", side_effect=transaction),
            patch.object(
                security, "factor", return_value={"$set": {"mfa.last_step": 12}}
            ),
            patch.object(
                security, "create_access_token", return_value="synthetic-access"
            ) as mint,
        ):
            try:
                result = operation(
                    security.SecurityAction(
                        current_password=self.password, code="123456"
                    ),
                    db,
                    initial,
                )
            except HTTPException as error:
                return error, db, mint.call_count
            return result, db, mint.call_count

    def test_password_reset_during_mfa_mutation_cannot_recreate_revoked_access(self):
        with patch.dict(os.environ, {"ADMIN_MFA_REQUIRED": "false"}):
            for operation in (security.disable, security.replace_recovery_codes):
                with self.subTest(operation=operation.__name__):
                    initial = self.actor()
                    current = {
                        **initial,
                        "hashed_password": self.changed_hash,
                        "token_version": 5,
                    }
                    result, db, minted = self.invoke(operation, initial, current)
                    self.assertIsInstance(result, HTTPException)
                    self.assertEqual(result.status_code, 409)
                    self.assertEqual(db.users.mutations, 0)
                    self.assertEqual(minted, 0)

    def test_logout_during_mfa_mutation_cannot_recreate_revoked_access(self):
        with patch.dict(os.environ, {"ADMIN_MFA_REQUIRED": "false"}):
            for operation in (security.disable, security.replace_recovery_codes):
                with self.subTest(operation=operation.__name__):
                    initial = self.actor()
                    result, db, minted = self.invoke(
                        operation, initial, {**initial, "token_version": 5}
                    )
                    self.assertEqual(result.status_code, 409)
                    self.assertEqual(db.users.mutations, 0)
                    self.assertEqual(minted, 0)

    def test_changed_password_hash_is_checked_even_if_version_was_not_incremented(self):
        with patch.dict(os.environ, {"ADMIN_MFA_REQUIRED": "false"}):
            for operation in (security.disable, security.replace_recovery_codes):
                with self.subTest(operation=operation.__name__):
                    initial = self.actor()
                    result, db, minted = self.invoke(
                        operation,
                        initial,
                        {**initial, "hashed_password": self.changed_hash},
                    )
                    self.assertEqual(result.status_code, 409)
                    self.assertEqual(db.users.mutations, 0)
                    self.assertEqual(minted, 0)

    def test_admin_mfa_policy_is_rechecked_at_mutation_time(self):
        with patch.dict(os.environ, {"ADMIN_MFA_REQUIRED": "false"}):
            initial = {**self.actor(), "recruitment_admin": True}
            result, db, minted = self.invoke(
                security.disable,
                initial,
                initial,
                mutate_policy=lambda: os.environ.update(ADMIN_MFA_REQUIRED="true"),
            )
            self.assertEqual(result.status_code, 403)
            self.assertEqual(db.users.mutations, 0)
            self.assertEqual(minted, 0)

    def test_promotion_to_admin_before_transaction_cannot_disable_required_mfa(self):
        with patch.dict(os.environ, {"ADMIN_MFA_REQUIRED": "true"}):
            initial = self.actor()
            result, db, minted = self.invoke(
                security.disable, initial, {**initial, "recruitment_admin": True}
            )
            self.assertEqual(result.status_code, 403)
            self.assertEqual(db.users.mutations, 0)
            self.assertEqual(minted, 0)

    def test_unchanged_authenticated_credentials_can_still_manage_mfa(self):
        with patch.dict(os.environ, {"ADMIN_MFA_REQUIRED": "false"}):
            for operation in (security.disable, security.replace_recovery_codes):
                with self.subTest(operation=operation.__name__):
                    initial = self.actor()
                    result, db, minted = self.invoke(operation, initial, initial)
                    self.assertEqual(result["access_token"], "synthetic-access")
                    self.assertEqual(db.users.rows[0]["token_version"], 5)
                    self.assertEqual(minted, 1)


class RestoreSessionGenerationTests(unittest.TestCase):
    def test_restore_rejects_sessions_from_both_before_and_after_the_snapshot(self):
        uid = ObjectId()
        stamp = datetime.now(timezone.utc)
        snapshot = {
            "format": 1,
            "kind": "snapshot",
            "database": "synthetic-source",
            "created_at": stamp,
            "collections": {
                "users": [
                    {
                        "_id": uid,
                        "name": "Synthetic restored account",
                        "email": "restore@example.com",
                        "token_version": 0,
                    }
                ]
            },
            "indexes": {},
        }
        journal = {
            "format": 1,
            "kind": "erasures",
            "database": "synthetic-source",
            "created_at": stamp,
            "erasures": [],
        }
        old = create_access_token(str(uid), 0)
        issued_after_backup = create_access_token(str(uid), 1)
        db = Database()
        with (
            patch(
                "scripts.database_backup.read_archive", side_effect=[snapshot, journal]
            ),
            patch("scripts.database_backup.secrets.randbits", return_value=17),
            patch.dict(os.environ, {"ADMIN_MFA_REQUIRED": "false"}),
        ):
            restore(db, "synthetic-backup", "synthetic-journal")
            generation = db.users.rows[0]["token_version"]
            self.assertEqual(generation, (1 << 60) | 17)
            self.assertEqual(
                BSON(BSON.encode({"version": generation})).decode()["version"],
                generation,
            )
            for token in (old, issued_after_backup):
                with (
                    self.subTest(version=decode_token(token)["version"]),
                    self.assertRaises(HTTPException) as caught,
                ):
                    require_user("Bearer " + token, db)
                self.assertEqual(caught.exception.status_code, 401)
            fresh = create_access_token(str(uid), generation)
            self.assertEqual(require_user("Bearer " + fresh, db)["_id"], uid)


class BackupCursorLimitTests(unittest.TestCase):
    def test_oversized_backup_stops_before_consuming_the_whole_cursor(self):
        class Cursor:
            consumed = 0
            closed = False

            def batch_size(self, size):
                return self

            def __iter__(self):
                for number in range(1000):
                    self.consumed += 1
                    yield {"payload": "x" * 20, "number": number}

            def close(self):
                self.closed = True

        class Session:
            def __enter__(self):
                return self

            def __exit__(self, *arguments):
                return False

            def with_transaction(self, callback, **options):
                return callback(self)

        cursor = Cursor()
        collection = SimpleNamespace(
            list_indexes=lambda: [], find=lambda *args, **kwargs: cursor
        )

        class Target:
            name = "synthetic-backup-source"
            client = SimpleNamespace(start_session=Session)
            operations_runs = None

            def list_collection_names(self):
                return ["users"]

            def __getitem__(self, name):
                return collection

        first_record_bytes = len(
            json_util.dumps(
                {"payload": "x" * 20, "number": 0},
                json_options=json_util.CANONICAL_JSON_OPTIONS,
            ).encode()
        )
        with (
            patch("scripts.database_backup.MAX_BYTES", first_record_bytes * 2),
            patch("scripts.database_backup.write_archive") as archive,
        ):
            with self.assertRaisesRegex(ValueError, "Snapshot exceeds"):
                backup(Target(), "never-created.isbackup")
            archive.assert_not_called()
        self.assertEqual(cursor.consumed, 3)
        self.assertTrue(cursor.closed)


if __name__ == "__main__":
    unittest.main()
