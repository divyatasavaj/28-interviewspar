"""Bounded readiness checks and non-identifying operational counters."""

import os
import threading
from collections import Counter
from time import monotonic

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.database import get_db
from app.service_checks import database_ready
from app.mail import mail_ready
from app.recruitment.core import require_admin
from app.routes.auth import require_user

router = APIRouter(tags=["operations"])
_started = monotonic()
_lock = threading.Lock()
_counts = Counter()


def record_response(status, seconds):
    with _lock:
        _counts["requests"] += 1
        _counts["server_errors"] += int(status >= 500)
        _counts["slow_requests"] += int(seconds > 2)


def readiness(db):
    ready, message = database_ready(db)
    security_ready = True
    if os.getenv("APP_ENV", "development").lower() == "production":
        from cryptography.fernet import Fernet

        try:
            Fernet(os.environ.get("MFA_ENCRYPTION_KEY", "").encode())
            security_ready = os.getenv("ADMIN_MFA_REQUIRED", "false").lower() == "true"
        except (ValueError, TypeError):
            security_ready = False
    return {
        "ready": ready and security_ready,
        "database": {"ready": ready, "message": message},
        "security_ready": security_ready,
    }


@router.get("/ready")
def ready(db=Depends(get_db)):
    result = readiness(db)
    return JSONResponse(
        {"status": "ready" if result["ready"] else "unavailable"},
        status_code=200 if result["ready"] else 503,
    )


@router.get("/operations/status")
def status(db=Depends(get_db), user=Depends(require_user)):
    require_admin(user)
    result = readiness(db)
    key_valid = False
    if os.getenv("MFA_ENCRYPTION_KEY"):
        from cryptography.fernet import Fernet

        try:
            Fernet(os.environ["MFA_ENCRYPTION_KEY"].encode())
            key_valid = True
        except (ValueError, TypeError):
            pass
    from app.routes.account_security import required

    with _lock:
        counters = dict(_counts)
    result.update(
        {
            "uptime_seconds": int(monotonic() - _started),
            "counters": counters,
            "email": {
                "configured": mail_ready(),
                "message": "Configured; delivery is tracked per message."
                if mail_ready()
                else "Disabled. In-app updates still work.",
            },
            "code_runner": {
                "configured": bool(os.getenv("JUDGE0_API_URL")),
                "message": "Configured. A sample run verifies execution."
                if os.getenv("JUDGE0_API_URL")
                else "Disabled. Configure an isolated runner to execute coding samples.",
            },
            "admin_security": {
                "required": required(user),
                "key_configured": key_valid,
                "admins_without_mfa": db.users.count_documents(
                    {"recruitment_admin": True, "mfa.enabled": {"$ne": True}}
                ),
            },
            "payments": {"mode": "test", "live_enabled": False},
        }
    )
    if result["ready"]:
        result["updates"] = {
            "queued": db.recruitment_notifications.count_documents(
                {"email_state": "pending"}
            ),
            "failed": db.recruitment_notifications.count_documents(
                {"email_state": "failed"}
            ),
        }
        last = db.operations_runs.find_one(
            {"kind": "backup"}, sort=[("completed_at", -1)]
        )
        result["backup"] = {
            "last_completed_at": last.get("completed_at") if last else None,
            "message": "No successful backup recorded."
            if not last
            else "A backup completed. Keep the encryption key separately and rehearse restore.",
        }
    return result
