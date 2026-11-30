import os
os.environ.setdefault("MONGODB_URL", "mongodb://localhost:27017")
os.environ.setdefault("JWT_SECRET", "test-recruitment-updates-secret")

import unittest
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from pydantic import ValidationError

from app.recruitment.notifications import (
    NotificationSettings, accessible, deliver_notifications, event_recipients,
    notifications, notify_event, read_notification, update_settings,
)
from app.recruitment.quality import QualityReview, create_review, review_access, quality_summary
from app.recruitment.finance import approve_quote
from app.recruitment.schemas import QuoteApproval
from app.recruitment.core import key


class RecruitmentUpdateTests(unittest.TestCase):
    def setUp(self):
        self.booking = {"_id": "booking", "org_id": "company", "version": 4,
                        "candidate_user_id": "candidate", "candidate_email": "candidate@example.com",
                        "interviewer_id": "expert", "college_id": "college", "college_consent": True,
                        "release_to_college": False, "status": "scheduled"}
        self.members = [{"user_id": "owner", "org_id": "company"},
                        {"user_id": "candidate", "org_id": "company"},
                        {"user_id": "expert", "org_id": "company"},
                        {"user_id": "coordinator", "org_id": "college"}]

    def test_private_evaluation_activity_only_notifies_company_and_not_actor(self):
        self.assertEqual(event_recipients(self.booking, "evaluation_submitted", self.members, "expert"), {"owner": "staff"})
        self.assertEqual(event_recipients(self.booking, "evaluation_submitted", self.members, "owner"), {})

    def test_released_feedback_only_includes_consented_college_after_explicit_sharing(self):
        self.assertEqual(event_recipients(self.booking, "release_feedback", self.members, "owner"), {"candidate": "candidate"})
        self.booking["release_to_college"] = True
        self.assertEqual(event_recipients(self.booking, "release_feedback", self.members, "owner"),
                         {"candidate": "candidate", "coordinator": "college"})

    def test_appointment_changes_notify_accepted_candidate_and_assigned_expert(self):
        result = event_recipients(self.booking, "assignment_offered", self.members, "owner")
        self.assertEqual(result, {"candidate": "candidate", "expert": "interviewer"})
        self.booking["candidate_user_id"] = None
        self.assertNotIn("candidate", event_recipients(self.booking, "cancel", self.members, "owner").values())

    def test_enqueuing_is_transactional_idempotent_and_email_requires_opt_in_at_event(self):
        db = MagicMock()
        db.recruitment_bookings.find_one.return_value = self.booking
        db.recruitment_memberships.find.return_value = self.members
        db.users.find_one.return_value = {"email_verified": True}
        notify_event(db, {"_id": "owner"}, "assignment_offered", "booking", session="transaction")
        calls = db.recruitment_notifications.update_one.call_args_list
        self.assertEqual(len(calls), 2)
        ids = {call.args[0]["_id"] for call in calls}
        for call in calls:
            document = call.args[1]["$setOnInsert"]
            self.assertEqual(document["email_state"], "suppressed")
            self.assertEqual(call.kwargs["session"], "transaction")
            self.assertTrue(call.kwargs["upsert"])
            self.assertNotIn("meeting_url", document)
            self.assertNotIn("evaluation", document)
        db.recruitment_notifications.reset_mock()
        notify_event(db, {"_id": "owner"}, "assignment_offered", "booking", session="transaction")
        self.assertEqual(ids, {call.args[0]["_id"] for call in db.recruitment_notifications.update_one.call_args_list})

    def test_changing_private_hiring_decisions_does_not_notify_candidates(self):
        db = MagicMock()
        for event in ("shortlist", "reject", "hire", "hold"):
            notify_event(db, {"_id": "owner"}, event, "booking")
        db.recruitment_bookings.find_one.assert_not_called()

    def test_real_quote_approval_keeps_quote_audit_entity_and_notifies_the_assigned_expert(self):
        db = MagicMock()
        booking = {**deepcopy(self.booking), "status": "offered", "quote_id": "quote-one"}
        db.__getitem__.side_effect = lambda name: getattr(db, name)
        db.recruitment_bookings.find_one.side_effect = lambda query, **kwargs: booking if query["_id"] == "booking" else None
        db.recruitment_bookings.replace_one.return_value.modified_count = 1
        db.recruitment_quotes.find_one.return_value = {"_id": "quote-one"}
        db.recruitment_organizations.find_one.return_value = {"_id": "company", "verification": "approved"}
        db.recruitment_memberships.find_one.return_value = {"role": "owner"}
        db.recruitment_memberships.find.return_value = self.members
        db.users.find_one.return_value = {"email_verified": True, "recruitment_email_updates": False}
        owner = {"_id": "owner", "email": "owner@example.com", "email_verified": True}
        with patch("app.recruitment.finance.transact", side_effect=lambda database, action: action("transaction")), patch(
                "app.recruitment.finance.booking_view", return_value={"_id": "booking"}):
            approve_quote("booking", QuoteApproval(version=4), db=db, user=owner)
        event = db.recruitment_audit.insert_one.call_args.args[0]
        self.assertEqual(event["entity_id"], "quote-one")
        self.assertEqual(event["details"]["booking_id"], "booking")
        created = db.recruitment_notifications.update_one.call_args
        self.assertEqual(db.recruitment_notifications.update_one.call_count, 1)
        self.assertEqual(created.args[0]["_id"], key("booking", "5", "test_quote_approved", "expert"))
        update = created.args[1]["$setOnInsert"]
        self.assertEqual(update["booking_id"], "booking")
        self.assertEqual(update["user_id"], "expert")
        self.assertEqual(update["audience"], "interviewer")
        self.assertEqual(created.kwargs["session"], "transaction")

    def test_access_is_rechecked_when_membership_or_assignment_changes(self):
        db = MagicMock()
        db.recruitment_bookings.find_one.return_value = self.booking
        row = {"booking_id": "booking", "audience": "staff"}
        with patch("app.recruitment.notifications.role_for_booking", return_value="candidate"):
            self.assertFalse(accessible(db, row, {"_id": "candidate"}))
        with patch("app.recruitment.notifications.role_for_booking", side_effect=HTTPException(404)):
            self.assertFalse(accessible(db, row, {"_id": "former-member"}))

    def test_reassigned_expert_notice_does_not_grant_booking_access(self):
        db = MagicMock()
        db.recruitment_bookings.find_one.return_value = self.booking
        row = {"_id": "notice", "booking_id": "booking", "user_id": "former-expert", "audience": "former_interviewer"}
        self.assertTrue(accessible(db, row, {"_id": "former-expert"}))
        cursor = db.recruitment_notifications.find.return_value.sort.return_value.skip.return_value
        cursor.limit.return_value = [row]
        result = notifications(offset=0, limit=20, db=db, user={"_id": "former-expert"})
        self.assertIsNone(result["items"][0]["booking_id"])

    def test_other_users_cannot_read_or_mark_a_notification(self):
        db = MagicMock()
        db.recruitment_notifications.find_one.return_value = None
        with self.assertRaises(HTTPException) as error:
            read_notification("foreign-notice", db=db, user={"_id": "outsider"})
        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(db.recruitment_notifications.find_one.call_args.args[0]["user_id"], "outsider")

    def test_preferences_reject_coercion_and_unverified_email_opt_in(self):
        with self.assertRaises(ValidationError):
            NotificationSettings(email_enabled="true")
        with self.assertRaises(HTTPException) as error:
            update_settings(NotificationSettings(email_enabled=True), db=MagicMock(), user={"_id": "person"})
        self.assertEqual(error.exception.status_code, 403)

    @patch("app.recruitment.notifications.mail_ready", return_value=True)
    def test_smtp_failure_retries_without_losing_in_app_update(self, _):
        db = MagicMock()
        stamp = datetime.now(timezone.utc)
        row = {"_id": "notice", "user_id": "expert", "booking_id": "booking", "attempts": 1,
               "audience": "interviewer", "title": "Interview confirmed", "message": "Open the interview."}
        db.recruitment_notifications.find_one_and_update.side_effect = [row, None]
        db.users.find_one.return_value = {"_id": "expert", "email": "expert@example.com", "email_verified": True, "recruitment_email_updates": True}
        with patch("app.recruitment.notifications.accessible", return_value=True), patch("app.recruitment.notifications.app_url", return_value="http://localhost/recruitment"), patch("app.recruitment.notifications.send_email", side_effect=OSError("smtp unavailable")):
            deliver_notifications(db, stamp)
        change = db.recruitment_notifications.update_one.call_args.args[1]
        self.assertEqual(change["$set"]["email_state"], "pending")
        self.assertGreater(change["$set"]["next_attempt_at"], stamp)
        db.recruitment_notifications.delete_one.assert_not_called()


class QualityReviewTests(unittest.TestCase):
    def body(self, **changes):
        return QualityReview(**{"version": 3, "evaluation_revision": 1, "evidence_quality": 4,
            "job_relevance": 5, "professionalism": 4, "note": "Specific examples supported the evaluation evidence.", **changes})

    def test_quality_dimensions_are_observed_integer_ratings_with_supporting_evidence(self):
        for changes in ({"evidence_quality": True}, {"job_relevance": 4.5}, {"professionalism": 6}, {"note": "Good"}):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                self.body(**changes)

    def test_candidates_cannot_read_private_interviewer_reviews_even_if_admin(self):
        booking = {"candidate_user_id": "person"}
        with self.assertRaises(HTTPException) as error:
            review_access(None, booking, {"_id": "person", "recruitment_admin": True})
        self.assertEqual(error.exception.status_code, 404)

    def test_experts_cannot_review_themselves_even_if_admin(self):
        db = MagicMock()
        db.recruitment_bookings.find_one.return_value = {"_id": "booking", "candidate_user_id": "candidate", "interviewer_id": "person"}
        db.__getitem__.return_value = db.recruitment_bookings
        with patch("app.recruitment.quality.transact", side_effect=lambda db, action: action("transaction")):
            with self.assertRaises(HTTPException) as error:
                create_review("booking", self.body(), db, {"_id": "person", "recruitment_admin": True})
        self.assertEqual(error.exception.status_code, 403)

    def test_quality_summary_uses_latest_revision_once_and_exposes_no_notes(self):
        db = MagicMock()
        db.recruitment_quality_reviews.aggregate.return_value = []
        quality_summary(db, {"interviewer_id": "expert"}, 0, 20)
        pipeline = db.recruitment_quality_reviews.aggregate.call_args.args[0]
        self.assertEqual(pipeline[2]["$group"]["_id"], "$booking_id")
        grouped = next(stage["$group"] for stage in pipeline if "$group" in stage and stage["$group"]["_id"] == "$interviewer_id")
        self.assertNotIn("note", grouped)
        self.assertNotIn("recommendation", grouped)


if __name__ == "__main__":
    unittest.main()
