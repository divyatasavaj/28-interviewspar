import os
import atexit
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.server_api import ServerApi

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

MONGODB_URL = os.environ["MONGODB_URL"]

client = MongoClient(
    MONGODB_URL,
    server_api=ServerApi("1"),
    serverSelectionTimeoutMS=5000,
    connectTimeoutMS=5000,
)
atexit.register(client.close)
db = client[os.getenv("MONGODB_DATABASE", "interspars")]


def get_db():
    return db


def init_db():
    try:
        client.admin.command("ping")
        print("MongoDB connected successfully")

        db.users.create_index("email", unique=True)
        for purpose in ("reset", "verify"):
            db.users.create_index(f"email_links.{purpose}.hash", sparse=True)
        db.users.create_index("preparation.reminder.enabled", sparse=True)
        db.resumes.create_index([("user_id", 1), ("_id", -1)])
        db.interview_sessions.create_index(
            [("user_id", 1), ("engine_version", 1), ("_id", -1)]
        )

        db.question_flags.create_index(
            [("session_id", 1), ("question_id", 1), ("reason", 1)], unique=True
        )
        db.role_requests.create_index([("status", 1), ("created_at", -1)])
        db.questions.create_index([("domain", 1), ("difficulty", 1)])

        db.sessions.create_index("user_id")
        db.sessions.create_index([("user_id", 1), ("status", 1)])

        db.answers.create_index("session_id")
        db.answers.create_index([("session_id", 1), ("question_id", 1)])

        db.integrity_logs.create_index("session_id")

        db.reports.create_index("session_id")
        db.reports.create_index("user_id")

        db.feedback.create_index("user_id")
        db.feedback.create_index("session_id")

        db.resume_assessments.create_index("assessment_id", unique=True)
        db.resume_assessments.create_index([("user_id", 1), ("created_at", -1)])
        db.resume_assessments.create_index(
            [("user_id", 1), ("assessment_mode", 1), ("created_at", -1)]
        )
        db.resume_assessments.create_index(
            [("user_id", 1), ("target_role_id", 1), ("created_at", -1)]
        )

        db.job_postings.create_index("record_id", unique=True)
        db.job_postings.create_index("source_id")
        db.job_postings.create_index("content_fingerprint")
        db.job_postings.create_index([("normalized_role_id", 1), ("posted_at", -1)])
        db.job_market_ingestion_runs.create_index("run_id", unique=True)
        db.job_market_ingestion_runs.create_index("dataset_version")
        db.unknown_job_skills.create_index("normalized_term", unique=True)
        db.role_rubrics.create_index([("role_id", 1), ("version", 1)], unique=True)

        db.video_sessions.create_index("user_id")
        db.video_sessions.create_index("interview_session_id")

        db.recruitment_memberships.create_index([("user_id", 1), ("active", 1)])
        db.recruitment_memberships.create_index([("org_id", 1), ("active", 1)])
        db.recruitment_invitations.create_index([("email", 1), ("status", 1), ("expires_at", 1)])
        db.recruitment_invitations.create_index([("org_id", 1), ("created_at", -1)])
        db.recruitment_invitations.create_index(
            [("org_id", 1), ("email", 1), ("kind", 1)],
            unique=True, partialFilterExpression={"status": "pending", "kind": "team"})
        db.recruitment_openings.create_index([("org_id", 1), ("created_at", -1)])
        db.recruitment_openings.create_index([("partner_college_ids", 1), ("status", 1)])
        db.recruitment_students.create_index([("org_id", 1), ("email", 1)], unique=True)
        db.recruitment_students.create_index("user_id")
        db.recruitment_bookings.create_index(
            [("job_id", 1), ("candidate_email", 1), ("round_key", 1)], unique=True)
        db.recruitment_bookings.create_index([("org_id", 1), ("created_at", -1)])
        db.recruitment_bookings.create_index([("interviewer_id", 1), ("status", 1), ("start", 1), ("end", 1)])
        db.recruitment_bookings.create_index([("candidate_email", 1), ("status", 1), ("start", 1), ("end", 1)])
        db.recruitment_bookings.create_index("candidate_user_id")
        db.recruitment_bookings.create_index("college_id")
        db.recruitment_professionals.create_index([("status", 1), ("created_at", -1)])
        db.recruitment_quotes.create_index([("booking_id", 1), ("created_at", -1)])
        db.recruitment_cases.create_index([("booking_id", 1), ("status", 1)])
        db.recruitment_cases.create_index([("created_by", 1), ("created_at", -1)])
        db.recruitment_audit.create_index([("org_id", 1), ("created_at", -1)])
        db.recruitment_audit.create_index([("entity_id", 1), ("created_at", -1)])
        db.recruitment_ledger.create_index([("booking_id", 1), ("created_at", -1)])
        db.recruitment_ledger.create_index([("interviewer_id", 1), ("created_at", -1)])
        db.recruitment_notifications.create_index([("user_id", 1), ("created_at", -1), ("_id", -1)])
        db.recruitment_notifications.create_index([("email_state", 1), ("next_attempt_at", 1), ("created_at", 1)])
        db.recruitment_notifications.create_index([("email_state", 1), ("lease_until", 1)])
        db.recruitment_quality_reviews.create_index([("booking_id", 1), ("evaluation_revision", 1)], unique=True)
        db.recruitment_quality_reviews.create_index([("interviewer_id", 1), ("created_at", -1)])
        db.recruitment_templates.create_index([("org_id", 1), ("name_key", 1)], unique=True)
        db.recruitment_templates.create_index([("org_id", 1), ("created_at", -1)])
        db.recruitment_organizations.create_index([("verification", 1), ("kind", 1), ("created_at", -1)])
        db.recruitment_students.create_index([("org_id", 1), ("created_at", -1), ("_id", -1)])
        db.recruitment_bookings.create_index([("college_id", 1), ("college_consent", 1), ("candidate_email", 1), ("created_at", -1)])
        db.recruitment_partnerships.create_index([("organization_ids", 1), ("created_at", -1)])
        db.recruitment_partnerships.create_index([("college_id", 1), ("status", 1)])
        db.recruitment_collaborations.create_index([("organization_ids", 1), ("created_at", -1)])
        db.recruitment_collaborations.create_index([("partnership_id", 1), ("status", 1)])
        db.recruitment_interviewer_opportunities.create_index([("org_id", 1), ("created_at", -1)])
        db.recruitment_interviewer_opportunities.create_index([("status", 1), ("created_at", -1)])
        db.recruitment_interviewer_applications.create_index([("org_id", 1), ("status", 1)])
        db.recruitment_interviewer_applications.create_index([("interviewer_id", 1), ("created_at", -1)])
        db.recruitment_interviewer_applications.create_index([("opportunity_id", 1), ("created_at", -1)])
        db.privacy_requests.create_index([("user_id", 1), ("created_at", -1)])
        db.privacy_requests.create_index([("status", 1), ("created_at", -1)])

        db.privacy_requests.create_index("user_id", unique=True, name="one_active_account_deletion", partialFilterExpression={"account_deletion_active": True})
        db.auth_challenges.create_index("expires_at", expireAfterSeconds=0)
        db.auth_challenges.create_index([("user_id", 1), ("used", 1)])
        db.recruitment_ownership_transfers.create_index([("to_user_id", 1), ("status", 1), ("expires_at", 1)])
        db.recruitment_imports.create_index([("org_id", 1), ("created_at", -1)])
        db.recruitment_partnerships.create_index([("status", 1), ("created_at", 1)])
        db.recruitment_collaborations.create_index([("status", 1), ("created_at", 1)])
        db.account_erasures.create_index([("completed_at", 1), ("last_reconciled_at", 1)])
        db.operations_runs.create_index([("kind", 1), ("completed_at", -1)])
        print("MongoDB indexes created")
    except Exception:
        raise RuntimeError(
            "MongoDB is unavailable; check MONGODB_URL and network access."
        ) from None
