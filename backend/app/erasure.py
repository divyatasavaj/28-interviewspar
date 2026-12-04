"""Owned-data erasure shared by the live review and isolated restore."""

PRIVATE_COLLECTIONS = (
    "resumes",
    "resume_assessments",
    "interview_sessions",
    "sessions",
    "reports",
    "feedback",
    "video_sessions",
    "role_requests",
    "question_flags",
    "integrity_logs",
)


def erase_private_data(db, uid, session=None):
    ids = []
    for collection in ("interview_sessions", "sessions"):
        ids.extend(
            item["_id"]
            for item in db[collection].find(
                {"user_id": uid}, {"_id": 1}, session=session
            )
        )
    both_ids = list(set(ids + [str(value) for value in ids]))
    for collection in (
        "answers",
        "integrity_logs",
        "question_flags",
        "reports",
        "feedback",
        "video_sessions",
    ):
        db[collection].delete_many(
            {
                "$or": [
                    {"user_id": uid},
                    {"session_id": {"$in": both_ids}},
                    {"interview_session_id": {"$in": both_ids}},
                ]
            },
            session=session,
        )
    for collection in PRIVATE_COLLECTIONS:
        db[collection].delete_many({"user_id": uid}, session=session)
    db.auth_challenges.delete_many({"user_id": uid}, session=session)
    db.recruitment_notifications.delete_many({"user_id": uid}, session=session)


def redact_retained(db, uid, email_address, session=None):
    """Preserve referenced hiring/finance facts, removing direct account contact fields."""
    db.recruitment_bookings.update_many(
        {"$or": [{"candidate_user_id": uid}, {"candidate_email": email_address}]},
        {
            "$set": {
                "candidate_name": "Deleted account",
                "candidate_email": "deleted+" + uid + "@example.invalid",
                "college_consent": False,
                "release_to_college": False,
                "availability": [],
                "candidate_erased": True,
            },
            "$inc": {"version": 1},
        },
        session=session,
    )
    db.recruitment_bookings.update_many(
        {"interviewer_id": uid},
        {
            "$set": {"interviewer_name": "Deleted account", "interviewer_erased": True},
            "$inc": {"version": 1},
        },
        session=session,
    )
    db.recruitment_students.update_many(
        {"$or": [{"user_id": uid}, {"email": email_address}]},
        {
            "$set": {
                "name": "Deleted account",
                "email": "deleted+" + uid + "@example.invalid",
                "status": "withdrawn",
                "share_with_employers": False,
                "screening_note": "",
            },
            "$inc": {"version": 1},
        },
        session=session,
    )
    db.recruitment_memberships.update_many(
        {"user_id": uid},
        {"$set": {"active": False, "name": "Deleted account", "email": ""}},
        session=session,
    )
    db.recruitment_invitations.update_many(
        {"email": email_address},
        {
            "$set": {
                "email": "deleted+" + uid + "@example.invalid",
                "status": "revoked",
            },
            "$unset": {"token_hash": ""},
        },
        session=session,
    )
    db.recruitment_professionals.delete_one({"_id": uid}, session=session)
    db.recruitment_interviewer_applications.update_many(
        {"interviewer_id": uid},
        {
            "$set": {
                "status": "withdrawn",
                "professional": {},
                "profile_snapshot": {},
                "profile": {},
                "name": "Deleted account",
                "email": "",
                "message": "",
                "note": "",
            },
            "$inc": {"version": 1},
        },
        session=session,
    )
    db.recruitment_ownership_transfers.delete_many(
        {"$or": [{"from_user_id": uid}, {"to_user_id": uid}]}, session=session
    )


def reconcile_recent_erasures(db, stamp=None):
    """Sweep late writes from requests that were in flight at deletion confirmation."""
    from datetime import datetime, timedelta, timezone

    stamp = stamp or datetime.now(timezone.utc)
    query = {
        "completed_at": {"$gte": stamp - timedelta(days=1)},
        "$or": [
            {"last_reconciled_at": {"$exists": False}},
            {"last_reconciled_at": {"$lte": stamp - timedelta(minutes=1)}},
        ],
    }
    for row in db.account_erasures.find(query).sort("completed_at", 1).limit(50):
        erase_private_data(db, row["_id"])
        db.account_erasures.update_one(
            {"_id": row["_id"]}, {"$set": {"last_reconciled_at": stamp}}
        )
