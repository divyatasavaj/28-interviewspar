"""Deployment jobs stay private, serverless workers stop, and upload caps stay safe."""

import asyncio
import os
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("MONGODB_URL", "mongodb://localhost:27017")
os.environ.setdefault("JWT_SECRET", "test-vercel-runtime-secret")

from fastapi import FastAPI
from fastapi.testclient import TestClient

import main
from app import reminders
from app.resume_intelligence import parser
from app.routes import deployment_jobs


class ScheduledJobTests(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        self.app.include_router(deployment_jobs.router, prefix="/api")
        self.database = MagicMock()
        self.database_dependency = MagicMock(return_value=self.database)
        self.app.dependency_overrides[deployment_jobs.recruitment_db] = lambda: self.database_dependency()
        self.client = TestClient(self.app)

    def test_missing_secret_disables_only_scheduler_without_running_work(self):
        with patch.dict(os.environ, {"CRON_SECRET": ""}), patch.object(deployment_jobs, "run_scheduled_jobs") as work:
            response = self.client.get("/api/internal/scheduled-jobs")
        self.assertEqual(response.status_code, 503)
        work.assert_not_called()
        self.database_dependency.assert_not_called()
        self.assertNotIn("CRON_SECRET", response.text)

    def test_absent_wrong_or_query_credentials_cannot_run_work(self):
        with patch.dict(os.environ, {"CRON_SECRET": "private-scheduler-token"}), patch.object(deployment_jobs, "run_scheduled_jobs") as work:
            for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic private-scheduler-token"}):
                response = self.client.get("/api/internal/scheduled-jobs?secret=private-scheduler-token", headers=headers)
                self.assertEqual(response.status_code, 401)
                self.assertNotIn("private-scheduler-token", response.text)
        work.assert_not_called()
        self.database_dependency.assert_not_called()

    def test_authenticated_call_waits_for_one_pass_with_utc_timestamp(self):
        with patch.dict(os.environ, {"CRON_SECRET": "private-scheduler-token"}), patch.object(deployment_jobs, "run_scheduled_jobs") as work:
            response = self.client.get("/api/internal/scheduled-jobs", headers={"Authorization": "Bearer private-scheduler-token"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        work.assert_called_once()
        database, stamp = work.call_args.args
        self.assertIs(database, self.database)
        self.assertEqual(stamp.tzinfo, timezone.utc)

    def test_pass_reuses_existing_delivery_claims_and_bounded_batches(self):
        stamp = datetime.now(timezone.utc)
        with patch.object(deployment_jobs, "reconcile_recent_erasures") as cleanup, patch.object(
            deployment_jobs, "deliver_scheduled_practice_reminders"
        ) as practice, patch.object(deployment_jobs, "generate_reminders") as recruitment, patch.object(
            deployment_jobs, "deliver_notifications"
        ) as delivery:
            deployment_jobs.run_scheduled_jobs(self.database, stamp)
        cleanup.assert_called_once_with(self.database, stamp)
        practice.assert_called_once_with(self.database, stamp)
        recruitment.assert_called_once_with(self.database, stamp)
        delivery.assert_called_once_with(self.database, stamp, batch_size=20)

    def test_practice_batch_caps_scan_and_regular_worker_keeps_existing_behavior(self):
        database = MagicMock()
        database.users.find.return_value.sort.return_value.limit.return_value = []
        database.users.find.return_value.__iter__.return_value = iter([])
        with patch.object(reminders, "mail_ready", return_value=True):
            reminders.deliver_due_reminders(database, datetime.now(timezone.utc), batch_size=100)
            database.users.find.return_value.sort.assert_called_once_with("_id", 1)
            database.users.find.return_value.sort.return_value.limit.assert_called_once_with(100)
            database.reset_mock()
            reminders.deliver_due_reminders(database, datetime.now(timezone.utc))
            database.users.find.return_value.sort.assert_not_called()


class PracticeReminderRotationTests(unittest.TestCase):
    def setUp(self):
        self.stamp = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
        self.state = {}
        self.users = [{"_id": index, "email": f"student{index}@example.com", "preparation": {
            "plan": {"interview_date": "2027-01-01"},
            "reminder": {"enabled": True, "days": [self.stamp.weekday()], "time": "10:00", "timezone": "UTC"},
        }} for index in range(240)]
        self.database = MagicMock()
        self.database.users.find.side_effect = self.find_users
        self.database.users.update_one.side_effect = self.mark_sent
        self.database.deployment_job_state.update_one.side_effect = self.update_state
        self.database.deployment_job_state.find_one_and_update.side_effect = self.claim_state
        public_url = patch.object(reminders, "app_url", side_effect=lambda path: "https://example.test" + path)
        public_url.start()
        self.addCleanup(public_url.stop)

    def find_users(self, query, projection):
        after = query.get("_id", {}).get("$gt", -1)
        rows = [deepcopy(user) for user in self.users if user["_id"] > after]
        cursor = MagicMock()
        cursor.sort.return_value.limit.side_effect = lambda limit: sorted(rows, key=lambda row: row["_id"])[:limit]
        return cursor

    def mark_sent(self, query, update):
        user = self.users[query["_id"]]
        matches = user["preparation"]["reminder"] == query["preparation.reminder"]
        if matches:
            user["preparation"]["reminder"]["last_slot"] = update["$set"]["preparation.reminder.last_slot"]
        return SimpleNamespace(modified_count=int(matches))

    def update_state(self, query, update, upsert=False):
        if "lease_token" in query and query["lease_token"] != self.state.get("lease_token"):
            return SimpleNamespace(matched_count=0)
        if not self.state:
            self.state.update(update.get("$setOnInsert", {}))
        self.state.update(update.get("$set", {}))
        for key in update.get("$unset", {}):
            self.state.pop(key, None)
        return SimpleNamespace(matched_count=1)

    def claim_state(self, query, update, **kwargs):
        stamp = query["$or"][1]["lease_until"]["$lte"]
        if self.state.get("lease_until", stamp) > stamp:
            return None
        self.state.update(update["$set"])
        return deepcopy(self.state)

    def test_all_accounts_after_first_hundred_are_checked_and_cursor_wraps(self):
        with patch.object(reminders, "mail_ready", return_value=True), patch.object(reminders, "send_email") as send:
            for expected_cursor in (99, 199, 239, 99):
                deployment_jobs.deliver_scheduled_practice_reminders(self.database, self.stamp)
                self.assertEqual(self.state["last_user_id"], expected_cursor)
                self.assertNotIn("lease_until", self.state)
            self.assertEqual(send.call_count, 240)
            self.assertEqual({call.args[0] for call in send.call_args_list}, {user["email"] for user in self.users})
            # The next weekly slot is checked across the saved cursor and wrap.
            for _ in range(3):
                deployment_jobs.deliver_scheduled_practice_reminders(self.database, self.stamp + timedelta(days=7))
            self.assertEqual(send.call_count, 480)

    def test_overlapping_scheduler_cannot_take_an_active_cursor_lease(self):
        self.state.update(last_user_id=99, lease_token="other-worker", lease_until=self.stamp + timedelta(minutes=1))
        with patch.object(deployment_jobs, "deliver_due_reminders") as practice:
            deployment_jobs.deliver_scheduled_practice_reminders(self.database, self.stamp)
        practice.assert_not_called()
        self.assertEqual(self.state["last_user_id"], 99)
        self.assertEqual(self.state["lease_token"], "other-worker")
        # A crashed worker's lease expires so a later invocation can continue.
        with patch.object(reminders, "mail_ready", return_value=True), patch.object(reminders, "send_email") as send:
            deployment_jobs.deliver_scheduled_practice_reminders(self.database, self.stamp + timedelta(minutes=2))
        self.assertEqual(self.state["last_user_id"], 199)
        self.assertNotIn("lease_until", self.state)
        self.assertEqual(send.call_count, 100)

    def test_failed_pass_releases_lease_and_retries_cursor_without_skipping(self):
        self.state["last_user_id"] = 99
        with patch.object(deployment_jobs, "deliver_due_reminders", side_effect=RuntimeError("temporary failure")):
            with self.assertRaises(RuntimeError):
                deployment_jobs.deliver_scheduled_practice_reminders(self.database, self.stamp)
        self.assertEqual(self.state["last_user_id"], 99)
        self.assertNotIn("lease_until", self.state)
        with patch.object(reminders, "mail_ready", return_value=True), patch.object(reminders, "send_email") as send:
            deployment_jobs.deliver_scheduled_practice_reminders(self.database, self.stamp)
        self.assertEqual(self.state["last_user_id"], 199)
        self.assertEqual(send.call_count, 100)


class BackgroundWorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_serverless_flag_does_not_start_persistent_workers(self):
        with patch.dict(os.environ, {"BACKGROUND_JOBS_ENABLED": "false"}), patch.object(main, "init_db") as initialize, patch.object(
            main, "reminder_loop", new_callable=AsyncMock
        ) as practice, patch.object(main, "notification_loop", new_callable=AsyncMock) as updates, patch.object(main.client, "close") as close:
            async with main.lifespan(main.app):
                initialize.assert_called_once()
                practice.assert_not_called()
                updates.assert_not_called()
            close.assert_called_once()

    async def test_regular_host_defaults_to_two_workers_and_cancels_them(self):
        async def worker(database):
            await asyncio.Event().wait()

        environment = {key: value for key, value in os.environ.items() if key != "BACKGROUND_JOBS_ENABLED"}
        with patch.dict(os.environ, environment, clear=True), patch.object(main, "init_db"), patch.object(
            main, "reminder_loop", side_effect=worker
        ) as practice, patch.object(main, "notification_loop", side_effect=worker) as updates, patch.object(main.client, "close"):
            async with main.lifespan(main.app):
                practice.assert_called_once_with(main.db)
                updates.assert_called_once_with(main.db)


class ResumeUploadLimitTests(unittest.TestCase):
    def test_default_and_host_specific_limit_stay_inside_original_ceiling(self):
        environment = {key: value for key, value in os.environ.items() if key != "RESUME_MAX_FILE_BYTES"}
        with patch.dict(os.environ, environment, clear=True):
            self.assertEqual(parser._configured_max_file_bytes(), 10 * 1024 * 1024)
        for size in (1, 4 * 1024 * 1024, 10 * 1024 * 1024):
            with self.subTest(size=size), patch.dict(os.environ, {"RESUME_MAX_FILE_BYTES": str(size)}):
                self.assertEqual(parser._configured_max_file_bytes(), size)

    def test_invalid_limits_fail_clearly_without_echoing_configuration(self):
        for value in ("", "not-a-number", "1.5", "0", "-1", str(10 * 1024 * 1024 + 1)):
            with self.subTest(value=value), patch.dict(os.environ, {"RESUME_MAX_FILE_BYTES": value}):
                with self.assertRaisesRegex(ValueError, "RESUME_MAX_FILE_BYTES must be an integer from 1 to 10485760"):
                    parser._configured_max_file_bytes()

    def test_host_limit_rejects_oversized_file_before_parsing_with_current_size(self):
        with patch.object(parser, "_extract_pdf") as extract:
            with self.assertRaises(parser.ResumeParseError) as error:
                parser.extract_document("resume.pdf", "application/pdf", b"x" * (4 * 1024 * 1024 + 1), max_bytes=4 * 1024 * 1024)
        self.assertEqual(error.exception.status_code, 413)
        self.assertEqual(error.exception.code, "file_too_large")
        self.assertIn("4 MB", error.exception.message)
        extract.assert_not_called()


if __name__ == "__main__":
    unittest.main()
