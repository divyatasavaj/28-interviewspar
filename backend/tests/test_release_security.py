"""Published TOTP vectors and offline archive safeguards, no external services."""

import base64
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "synthetic-release-security-test-key")
os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/unit")
from cryptography.fernet import Fernet
from app.routes.account_security import totp, matching_step, epoch
from app.auth import decode_access_token
from scripts.database_backup import read_archive, write_archive


class ReleaseSecurityTests(unittest.TestCase):
    def test_rfc6238_sha1_published_vectors(self):
        secret = base64.b32encode(b"12345678901234567890").decode()
        for timestamp, expected in [
            (59, "94287082"),
            (1111111109, "07081804"),
            (1111111111, "14050471"),
            (1234567890, "89005924"),
            (2000000000, "69279037"),
            (20000000000, "65353130"),
        ]:
            self.assertEqual(totp(secret, timestamp // 30, digits=8), expected)

    def test_factor_rejects_replay_and_non_ascii_numbers(self):
        secret = base64.b32encode(b"12345678901234567890").decode()
        with patch("app.routes.account_security.time.time", return_value=90):
            self.assertEqual(matching_step(secret, totp(secret, 3)), 3)
            self.assertIsNone(matching_step(secret, totp(secret, 3), 3))
            self.assertIsNone(matching_step(secret, "１２３４５６"))
            self.assertIsNone(matching_step(secret, "1234567"))

    def test_mfa_challenge_cannot_be_used_as_an_access_token(self):
        from jose import jwt
        from app.auth import SECRET_KEY, ALGORITHM

        token = jwt.encode(
            {"sub": "0123456789abcdef01234567", "purpose": "mfa_verify"},
            SECRET_KEY,
            algorithm=ALGORITHM,
        )
        self.assertIsNone(decode_access_token(token))

    def test_naive_database_dates_are_interpreted_as_utc(self):
        from datetime import datetime, timezone

        self.assertEqual(
            epoch(datetime(2026, 1, 1)),
            epoch(datetime(2026, 1, 1, tzinfo=timezone.utc)),
        )

    def test_encrypted_archive_rejects_tampering_and_wrong_key(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ, {"BACKUP_ENCRYPTION_KEY": Fernet.generate_key().decode()}
            ),
        ):
            path = Path(directory) / "backup.isbackup"
            write_archive(path, {"sensitive": "SYNTHETIC PRIVATE VALUE"})
            self.assertNotIn(b"PRIVATE VALUE", path.read_bytes())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(read_archive(path)["sensitive"], "SYNTHETIC PRIVATE VALUE")
            with self.assertRaises(FileExistsError):
                write_archive(path, {})
            original = path.read_bytes()
            path.write_bytes(original[:-2] + b"xx")
            with self.assertRaises(ValueError):
                read_archive(path)
            path.write_bytes(original)
            with patch.dict(
                os.environ, {"BACKUP_ENCRYPTION_KEY": Fernet.generate_key().decode()}
            ):
                with self.assertRaises(ValueError):
                    read_archive(path)


class ReadinessTests(unittest.TestCase):
    def test_database_probe_requires_a_writable_replica_set(self):
        from types import SimpleNamespace
        from app.service_checks import database_ready

        class Admin:
            def command(self, command):
                return {"isWritablePrimary": True}

        database = SimpleNamespace(
            command=lambda _: {"ok": 1}, client=SimpleNamespace(admin=Admin())
        )
        self.assertFalse(database_ready(database)[0])
        database.client.admin.command = lambda _: {
            "isWritablePrimary": True,
            "setName": "test",
        }
        self.assertTrue(database_ready(database)[0])
        database.client.admin.command = lambda _: {
            "isWritablePrimary": False,
            "setName": "test",
        }
        self.assertFalse(database_ready(database)[0])

    def test_production_readiness_requires_valid_admin_mfa_configuration(self):
        from app.operations import readiness

        with (
            patch("app.operations.database_ready", return_value=(True, "Connected")),
            patch.dict(
                os.environ,
                {
                    "APP_ENV": "production",
                    "ADMIN_MFA_REQUIRED": "false",
                    "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
                },
            ),
        ):
            self.assertFalse(readiness(None)["ready"])
            with patch.dict(os.environ, {"ADMIN_MFA_REQUIRED": "true"}):
                self.assertTrue(readiness(None)["ready"])
                with patch.dict(os.environ, {"MFA_ENCRYPTION_KEY": "invalid"}):
                    self.assertFalse(readiness(None)["ready"])


if __name__ == "__main__":
    unittest.main()
