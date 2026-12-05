"""Authenticator second factor: encrypted seeds, replay checks and one-use recovery."""

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from datetime import timedelta, timezone
from urllib.parse import quote, urlencode

from bson import ObjectId
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, Header, HTTPException
from jose import jwt
from pydantic import Field

from app.auth import (
    ALGORITHM,
    SECRET_KEY,
    create_access_token,
    decode_token,
    verify_password,
)
from app.database import get_db
from app.recruitment.core import now, transact, user_id
from app.recruitment.schemas import Input
from app.routes.auth import require_user

router = APIRouter(prefix="/auth/security", tags=["account security"])


def epoch(value):
    return (
        value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    ).timestamp()


def required(user):
    return (
        user.get("recruitment_admin") is True
        and user.get("admin_password_only_login") is not True
        and os.getenv("ADMIN_MFA_REQUIRED", "false").lower() == "true"
    )


def cipher():
    value = os.getenv("MFA_ENCRYPTION_KEY", "")
    if not value:
        raise HTTPException(
            503,
            "Two-step setup is not configured. Ask the platform operator to configure the account security key.",
        )
    try:
        return Fernet(value.encode())
    except (ValueError, TypeError):
        raise HTTPException(503, "Account security configuration is invalid.") from None


def totp(secret, step=None, digits=6, algorithm=hashlib.sha1):
    counter = int(time.time() // 30) if step is None else int(step)
    digest = hmac.new(
        base64.b32decode(secret), struct.pack(">Q", counter), algorithm
    ).digest()
    offset = digest[-1] & 15
    number = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (
        10**digits
    )
    return str(number).zfill(digits)


def matching_step(secret, code, last=-1):
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        return None
    current = int(time.time() // 30)
    for step in (current, current - 1, current + 1):
        if step > last and hmac.compare_digest(totp(secret, step), code):
            return step
    return None


def recovery_digest(code):
    return hashlib.sha256(code.replace("-", "").strip().lower().encode()).hexdigest()


def recovery_codes():
    codes = [secrets.token_hex(8) for _ in range(10)]
    return codes, [recovery_digest(value) for value in codes]


def issue_challenge(db, user):
    cipher()  # fail closed before issuing an unusable challenge
    if user.get("mfa_locked_until") and epoch(user["mfa_locked_until"]) > time.time():
        raise HTTPException(
            429, "Too many security attempts. Wait five minutes and try again."
        )
    purpose = "mfa_verify" if user.get("mfa", {}).get("enabled") else "mfa_enroll"
    nonce = secrets.token_urlsafe(32)
    expiry = now() + timedelta(minutes=10)
    db.auth_challenges.insert_one(
        {
            "_id": hashlib.sha256(nonce.encode()).hexdigest(),
            "user_id": user_id(user),
            "purpose": purpose,
            "version": user.get("token_version", 0),
            "attempts": 0,
            "expires_at": expiry,
            "used": False,
        }
    )
    token = jwt.encode(
        {
            "sub": user_id(user),
            "purpose": purpose,
            "jti": nonce,
            "version": user.get("token_version", 0),
            "exp": expiry,
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    return {
        "mfa_required": True,
        "enrollment_required": purpose == "mfa_enroll",
        "challenge_token": token,
        "token_type": "mfa_challenge",
    }


class SecurityAction(Input):
    current_password: str = Field(default="", max_length=72)
    code: str = Field(default="", max_length=64)
    challenge_token: str = Field(default="", max_length=2000)


def challenge_user(db, token, purpose=None, session=None):
    payload = decode_token(token)
    if (
        not payload
        or payload.get("purpose") not in {"mfa_verify", "mfa_enroll"}
        or (purpose and payload.get("purpose") != purpose)
        or not ObjectId.is_valid(payload.get("sub", ""))
    ):
        raise HTTPException(401, "Security check expired. Start sign-in again.")
    user = db.users.find_one({"_id": ObjectId(payload["sub"])}, session=session)
    row = db.auth_challenges.find_one(
        {
            "_id": hashlib.sha256(payload.get("jti", "").encode()).hexdigest(),
            "used": False,
            "attempts": {"$lt": 5},
            "expires_at": {"$gt": now()},
        },
        session=session,
    )
    if (
        not user
        or not row
        or user.get("token_version", 0) != payload.get("version")
        or row["user_id"] != user_id(user)
    ):
        raise HTTPException(401, "Security check expired. Start sign-in again.")
    if user.get("mfa_locked_until") and epoch(user["mfa_locked_until"]) > time.time():
        raise HTTPException(
            429, "Too many security attempts. Wait five minutes and try again."
        )
    return user, row


def actor(db, body, authorization, purpose="mfa_enroll"):
    if body.challenge_token:
        user, _ = challenge_user(db, body.challenge_token, purpose)
        return user
    user = require_user(authorization, db)
    if user.get("mfa_locked_until") and epoch(user["mfa_locked_until"]) > time.time():
        raise HTTPException(
            429, "Too many security attempts. Wait five minutes and try again."
        )
    if not verify_password(body.current_password, user["hashed_password"]):
        raise HTTPException(400, "Current password is incorrect.")
    return user


def failure(db, user, challenge=None):
    # Per-account throttle survives issuing fresh challenges and process restarts.
    from pymongo import ReturnDocument

    stamp = now()
    window = user.get("mfa_failure_window")
    if not window or epoch(window) < time.time() - 300:
        db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {"mfa_failure_window": stamp, "mfa_failures": 0}},
        )
    updated = db.users.find_one_and_update(
        {"_id": user["_id"]},
        {"$inc": {"mfa_failures": 1}},
        return_document=ReturnDocument.AFTER,
    )
    if updated and updated.get("mfa_failures", 0) >= 10:
        db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {"mfa_locked_until": stamp + timedelta(minutes=5)}},
        )
    if challenge:
        db.auth_challenges.update_one(
            {"_id": challenge["_id"]}, {"$inc": {"attempts": 1}}
        )
    raise HTTPException(
        400,
        "Code is incorrect, expired or already used. Try a fresh authenticator code or an unused recovery code.",
    )


def decrypt_seed(value):
    try:
        return cipher().decrypt(value.encode()).decode()
    except InvalidToken:
        raise HTTPException(
            503, "Account security key cannot unlock this account. Contact support."
        ) from None


def factor(user, code):
    settings = user.get("mfa", {})
    if not settings.get("enabled"):
        return None
    step = matching_step(
        decrypt_seed(settings["secret"]), code, settings.get("last_step", -1)
    )
    if step is not None:
        return {"$set": {"mfa.last_step": step}}
    digest = recovery_digest(code)
    if digest in settings.get("recovery_hashes", []):
        return {"$pull": {"mfa.recovery_hashes": digest}}
    return None


def current_security_account(db, authenticated, session):
    """A delayed security action must not recreate a session revoked meanwhile."""
    current = db.users.find_one({"_id": authenticated["_id"]}, session=session)
    if (
        not current
        or current.get("token_version", 0) != authenticated.get("token_version", 0)
        or current.get("hashed_password") != authenticated.get("hashed_password")
    ):
        raise HTTPException(
            409, "Account credentials changed. Sign in again before retrying."
        )
    return current


@router.get("")
def state(user=Depends(require_user)):
    return {
        "enabled": user.get("mfa", {}).get("enabled", False),
        "required": required(user),
        "setup_available": bool(os.getenv("MFA_ENCRYPTION_KEY")),
        "recovery_codes_remaining": len(user.get("mfa", {}).get("recovery_hashes", [])),
    }


@router.post("/enroll")
def enroll(
    body: SecurityAction,
    authorization: str | None = Header(default=None),
    db=Depends(get_db),
):
    user = actor(db, body, authorization)
    if user.get("mfa", {}).get("enabled"):
        raise HTTPException(409, "Two-step sign-in is already enabled.")
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    encrypted = cipher().encrypt(secret.encode()).decode()
    db.users.update_one(
        {
            "_id": user["_id"],
            "token_version": user.get("token_version", 0),
            "mfa.enabled": {"$ne": True},
        },
        {
            "$set": {
                "mfa_pending": {
                    "secret": encrypted,
                    "expires_at": now() + timedelta(minutes=10),
                }
            }
        },
    )
    uri = (
        "otpauth://totp/"
        + quote("InterviewSpar:" + user["email"], safe="")
        + "?"
        + urlencode(
            {
                "secret": secret,
                "issuer": "InterviewSpar",
                "algorithm": "SHA1",
                "digits": 6,
                "period": 30,
            }
        )
    )
    return {
        "secret": secret,
        "uri": uri,
        "message": "Add this key to your authenticator, then confirm one code. Keep it private.",
    }


@router.post("/confirm")
def confirm(
    body: SecurityAction,
    authorization: str | None = Header(default=None),
    db=Depends(get_db),
):
    initial = actor(db, body, authorization)
    pending = initial.get("mfa_pending", {})
    if (
        initial.get("mfa", {}).get("enabled")
        or not pending
        or epoch(pending["expires_at"]) <= time.time()
    ):
        raise HTTPException(409, "Setup expired or changed. Start setup again.")
    step = matching_step(decrypt_seed(pending["secret"]), body.code)
    if step is None:
        failure(db, initial)
    codes, hashes = recovery_codes()

    def save(session):
        if body.challenge_token:
            _, challenge = challenge_user(
                db, body.challenge_token, "mfa_enroll", session
            )
            db.auth_challenges.update_one(
                {"_id": challenge["_id"], "used": False},
                {"$set": {"used": True}},
                session=session,
            )
        updated = db.users.update_one(
            {
                "_id": initial["_id"],
                "token_version": initial.get("token_version", 0),
                "mfa.enabled": {"$ne": True},
                "mfa_pending.secret": pending["secret"],
            },
            {
                "$set": {
                    "mfa": {
                        "enabled": True,
                        "secret": pending["secret"],
                        "last_step": step,
                        "recovery_hashes": hashes,
                        "enabled_at": now(),
                    },
                    "mfa_failures": 0,
                },
                "$unset": {"mfa_pending": "", "mfa_locked_until": ""},
                "$inc": {"token_version": 1},
            },
            session=session,
        )
        if updated.modified_count != 1:
            raise HTTPException(409, "Account changed. Start sign-in again.")
        return {
            "message": "Two-step sign-in enabled. Save your recovery codes now; they are shown once.",
            "recovery_codes": codes,
            "access_token": create_access_token(
                user_id(initial), initial.get("token_version", 0) + 1, mfa=True
            ),
        }

    return transact(db, save)


@router.post("/verify")
def verify(body: SecurityAction, db=Depends(get_db)):
    user, challenge = challenge_user(db, body.challenge_token, "mfa_verify")
    if not factor(user, body.code):
        failure(db, user, challenge)

    def consume(session):
        current, row = challenge_user(db, body.challenge_token, "mfa_verify", session)
        changes = factor(current, body.code)
        if not changes:
            raise HTTPException(409, "Code was already used. Try a fresh code.")
        changes.setdefault("$set", {}).update(mfa_failures=0)
        changes["$unset"] = {"mfa_locked_until": ""}
        db.users.update_one({"_id": current["_id"]}, changes, session=session)
        db.auth_challenges.update_one(
            {"_id": row["_id"], "used": False},
            {"$set": {"used": True}},
            session=session,
        )
        return {
            "access_token": create_access_token(
                user_id(current), current.get("token_version", 0), mfa=True
            ),
            "token_type": "bearer",
        }

    return transact(db, consume)


@router.post("/disable")
def disable(body: SecurityAction, db=Depends(get_db), user=Depends(require_user)):
    if required(user):
        raise HTTPException(
            403,
            "Administrators must keep two-step sign-in enabled. Use recovery codes if you lose your authenticator.",
        )
    if not verify_password(body.current_password, user["hashed_password"]):
        raise HTTPException(400, "Current password is incorrect.")
    if not factor(user, body.code):
        failure(db, user)

    def remove(session):
        current = current_security_account(db, user, session)
        if required(current):
            raise HTTPException(
                403, "Administrators must keep two-step sign-in enabled."
            )
        if not factor(current, body.code):
            raise HTTPException(409, "Code already used or account changed.")
        db.users.update_one(
            {"_id": current["_id"]},
            {"$unset": {"mfa": "", "mfa_pending": ""}, "$inc": {"token_version": 1}},
            session=session,
        )
        return {
            "message": "Two-step sign-in disabled.",
            "access_token": create_access_token(
                user_id(current), current.get("token_version", 0) + 1
            ),
        }

    return transact(db, remove)


@router.post("/recovery-codes")
def replace_recovery_codes(
    body: SecurityAction, db=Depends(get_db), user=Depends(require_user)
):
    if not verify_password(body.current_password, user["hashed_password"]):
        raise HTTPException(400, "Current password is incorrect.")
    if not factor(user, body.code):
        failure(db, user)
    codes, hashes = recovery_codes()

    def replace(session):
        current = current_security_account(db, user, session)
        changes = factor(current, body.code)
        if not changes:
            raise HTTPException(409, "Code already used or account changed.")
        changes.pop("$pull", None)  # the old recovery set is replaced in full
        changes.setdefault("$set", {})["mfa.recovery_hashes"] = hashes
        changes["$inc"] = {"token_version": 1}
        db.users.update_one({"_id": user["_id"]}, changes, session=session)
        return {
            "message": "Recovery codes replaced. Previous recovery codes no longer work.",
            "recovery_codes": codes,
            "access_token": create_access_token(
                user_id(current), current.get("token_version", 0) + 1, mfa=True
            ),
        }

    return transact(db, replace)
