"""Read-only installation checks. Does not seed, reset, email or execute code."""

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


def check_setup(uri=None, database=None):
    checks = []
    if importlib.util.find_spec("dotenv"):
        from dotenv import dotenv_values

        settings = {**dotenv_values(ROOT / "backend/.env"), **os.environ}
    else:
        settings = dict(os.environ)

    def add(name, ok, message, required=True):
        checks.append(
            {"name": name, "ok": bool(ok), "required": required, "message": message}
        )

    add("Python", sys.version_info >= (3, 11), "Use Python 3.11 or newer.")
    configured_secret = settings.get("JWT_SECRET", "")
    add(
        "Account configuration",
        len(configured_secret) >= 32 and not configured_secret.startswith("replace-"),
        "Set a private random JWT_SECRET in backend/.env before starting the app.",
    )
    for name in (
        "dotenv",
        "fastapi",
        "pymongo",
        "httpx",
        "pydantic",
        "multipart",
        "groq",
        "numpy",
        "pandas",
        "sklearn",
        "langdetect",
        "cryptography",
        "bcrypt",
        "jose",
        "pdfplumber",
        "docx",
    ):
        add(
            name,
            importlib.util.find_spec(name) is not None,
            "Installed"
            if importlib.util.find_spec(name)
            else "Install backend/requirements.txt in your virtual environment.",
        )
    node = shutil.which("node")
    version = (
        subprocess.run(
            [node, "--version"], capture_output=True, text=True
        ).stdout.strip()
        if node
        else ""
    )
    try:
        parts = [int(value) for value in version.lstrip("v").split(".")[:2]]
        node_ok = (parts[0] == 20 and parts[1] >= 19) or (
            parts[0] >= 22 and (parts[0] != 22 or parts[1] >= 12)
        )
    except (IndexError, ValueError):
        node_ok = False
    add("Node", node_ok, version or "Install Node 22.12+.")
    add(
        "Frontend packages",
        (ROOT / "frontend/node_modules/@codemirror/state/package.json").exists(),
        "Run npm ci inside frontend if packages are missing.",
    )
    if uri and database and importlib.util.find_spec("pymongo"):
        from pymongo import MongoClient
        from app.service_checks import database_ready

        with MongoClient(
            uri, serverSelectionTimeoutMS=3000, connectTimeoutMS=3000
        ) as client:
            available, message = database_ready(client[database])
            add("Database", available, message)
    else:
        add(
            "Database",
            False,
            "Pass --mongo-url and --database to test the intended database. No default database is inspected.",
        )
    add(
        "Email",
        bool(settings.get("SMTP_HOST") and settings.get("SMTP_FROM")),
        "Optional locally. Needed for real account recovery and emailed notifications.",
        False,
    )
    add(
        "Code runner",
        bool(settings.get("JUDGE0_API_URL")),
        "Optional locally. An isolated runner is required for sample execution.",
        False,
    )
    public_release = settings.get("APP_ENV", "development").lower() == "production"
    key_valid = False
    if importlib.util.find_spec("cryptography"):
        from cryptography.fernet import Fernet

        try:
            Fernet(settings.get("MFA_ENCRYPTION_KEY", "").encode())
            key_valid = True
        except (ValueError, TypeError):
            pass
    add(
        "Admin security",
        key_valid
        and (
            not public_release
            or settings.get("ADMIN_MFA_REQUIRED", "false").lower() == "true"
        ),
        "Configure a persistent MFA key and require admin two-step sign-in before public release.",
        public_release,
    )
    return {
        "ready": all(item["ok"] for item in checks if item["required"]),
        "checks": checks,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mongo-url", default=os.getenv("SETUP_MONGODB_URL"))
    parser.add_argument("--database", default=os.getenv("SETUP_MONGODB_DATABASE"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = check_setup(args.mongo_url, args.database)
    except Exception:
        print(
            "Setup check failed. Check installed packages and the explicitly supplied database configuration."
        )
        raise SystemExit(1) from None
    if args.json:
        print(json.dumps(result))
    else:
        for item in result["checks"]:
            print(
                ("OK" if item["ok"] else "FIX" if item["required"] else "OPTIONAL")
                + " · "
                + item["name"]
                + ": "
                + item["message"]
            )
    raise SystemExit(0 if result["ready"] else 1)
