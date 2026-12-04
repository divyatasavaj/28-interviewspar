"""Authenticated, bounded maintenance passes for hosts without persistent workers."""

import asyncio
import os
from datetime import datetime, timedelta, timezone
from secrets import compare_digest
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.erasure import reconcile_recent_erasures
from app.recruitment.notifications import deliver_notifications
from app.recruitment.workflow_updates import generate_reminders
from app.reminders import deliver_due_reminders
from app.routes.recruitment import recruitment_db


router = APIRouter(prefix="/internal", tags=["deployment maintenance"])


def require_scheduler(request: Request):
    """Authenticate before resolving database access or performing any maintenance."""
    secret = os.getenv("CRON_SECRET", "")
    if not secret.strip():
        raise HTTPException(503, "Scheduled jobs are not configured.")
    authorization = request.headers.get("authorization", "")
    if not compare_digest(authorization.encode("utf-8"), ("Bearer " + secret).encode("utf-8")):
        raise HTTPException(401, "Not authorized.", headers={"WWW-Authenticate": "Bearer"})


def deliver_scheduled_practice_reminders(db, stamp):
    """Rotate bounded scans through every account, with a persistent leased cursor."""
    state = db.deployment_job_state
    identity = {"_id": "practice-reminders"}
    try:
        state.update_one(identity, {"$setOnInsert": {"last_user_id": None}}, upsert=True)
    except DuplicateKeyError:
        # Another cold instance may have initialized the same singleton.
        pass
    lease_token = uuid4().hex
    job = state.find_one_and_update({**identity, "$or": [
        {"lease_until": {"$exists": False}}, {"lease_until": {"$lte": stamp}},
    ]}, {"$set": {"lease_until": stamp + timedelta(minutes=5), "lease_token": lease_token}},
        return_document=ReturnDocument.AFTER)
    if job is None:
        return
    claim = {**identity, "lease_token": lease_token}
    release = {"lease_until": "", "lease_token": ""}
    try:
        previous = job.get("last_user_id")
        last_user_id = deliver_due_reminders(db, stamp, batch_size=100, after_user_id=previous)
        if last_user_id is None and previous is not None:
            last_user_id = deliver_due_reminders(db, stamp, batch_size=100)
        state.update_one(claim, {"$set": {"last_user_id": last_user_id}, "$unset": release})
    except Exception:
        state.update_one(claim, {"$unset": release})
        raise


def run_scheduled_jobs(db, stamp):
    """Reuse atomic reminder claims, leased mail delivery, and bounded cleanup."""
    reconcile_recent_erasures(db, stamp)
    deliver_scheduled_practice_reminders(db, stamp)
    generate_reminders(db, stamp)
    deliver_notifications(db, stamp, batch_size=20)


@router.get("/scheduled-jobs", include_in_schema=False)
async def scheduled_jobs(_=Depends(require_scheduler), db=Depends(recruitment_db)):
    await asyncio.to_thread(run_scheduled_jobs, db, datetime.now(timezone.utc))
    return {"status": "ok"}
