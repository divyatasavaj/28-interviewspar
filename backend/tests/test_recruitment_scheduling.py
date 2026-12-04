"""Scheduling suggestions and calendar privacy, using synthetic memory state."""
import copy
from datetime import datetime, timedelta, timezone
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/recruitment_unit")
os.environ.setdefault("JWT_SECRET", "test-only-recruitment-scheduling-key-with-enough-entropy")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from bson import ObjectId

from app.recruitment.core import key
from app.recruitment.scheduling import SLOT_LIMIT, calendar_document, suggested_slots
from app.routes.auth import require_user
from app.routes.recruitment import recruitment_db
from app.routes.recruitment_scheduling import router

CURRENT = datetime(2030, 1, 1, 8, 0, tzinfo=timezone.utc)
EXPERT = "507f1f77bcf86cd799439011"


def window(start=9, end=12):
    return {"start": CURRENT.replace(hour=start), "end": CURRENT.replace(hour=end)}


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def limit(self, maximum):
        self.rows = self.rows[:maximum]
        return self

    def __iter__(self):
        return iter(self.rows)


class Collection:
    def __init__(self, rows=()):
        self.rows = list(rows)

    @staticmethod
    def matches(row, query):
        for name, expected in query.items():
            if name == "$or":
                if not any(Collection.matches(row, part) for part in expected):
                    return False
                continue
            value = row.get(name)
            if isinstance(expected, dict):
                for operation, target in expected.items():
                    if operation == "$ne" and value == target:
                        return False
                    if operation == "$in" and value not in target:
                        return False
                    if operation == "$lt" and (value is None or value >= target):
                        return False
                    if operation == "$gt" and (value is None or value <= target):
                        return False
            elif value != expected:
                return False
        return True

    def find(self, query, projection=None, **kwargs):
        return Cursor([copy.deepcopy(row) for row in self.rows if self.matches(row, query)])

    def find_one(self, query, **kwargs):
        return next(iter(self.find(query)), None)


class Database:
    def __init__(self):
        self.recruitment_organizations = Collection([
            {"_id": "company", "name": "Synthetic company", "kind": "company", "verification": "approved"},
        ])
        self.recruitment_memberships = Collection([
            {"_id": key("company", "owner"), "active": True, "role": "owner"},
            {"_id": key("company", "viewer"), "active": True, "role": "viewer"},
            {"_id": key("college", "coordinator"), "active": True, "role": "owner"},
        ])
        self.recruitment_professionals = Collection([
            {"_id": EXPERT, "name": "Synthetic expert", "email": "expert@example.com", "status": "approved",
             "expertise": ["Backend"], "availability": [window()]},
        ])
        self.users = Collection([{"_id": ObjectId(EXPERT), "email_verified": True}])
        self.recruitment_interviewer_opportunities = Collection([{
            "_id":"award", "org_id":"company", "opening_id":"role", "status":"allocated",
            "allocated_interviewer_id":EXPERT, "allocated_application_id":"application", "booked_interviews":0,
            "allocation_snapshot":{"opening_id":"role", "planned_interviews":3, "fee_per_interview_minor":50000,
                "evaluation_criteria":[{"id":"api", "label":"API design", "max_score":5,"guidance":"Explain API tradeoffs with evidence."}]},
        }])
        self.recruitment_interviewer_applications = Collection([{
            "_id":"application", "opportunity_id":"award", "interviewer_id":EXPERT, "status":"accepted",
        }])
        self.recruitment_bookings = Collection([
            {"_id": "booking", "org_id": "company", "job_id":"role", "org_name": "Synthetic company", "version": 2,
             "candidate_user_id": "candidate", "candidate_email": "candidate@example.com",
             "college_id": "college", "college_consent": True,
             "interviewer_id": EXPERT, "status": "scheduled", "start": window()["start"],
             "end": window()["start"] + timedelta(minutes=30), "availability": [window()],
             "accepted_at": CURRENT - timedelta(days=1), "updated_at": CURRENT,
             "job_snapshot": {"title": "Backend developer", "domain": "Backend"},
             "meeting_url": "https://meet.example.com/private-room"},
        ])

    def __getitem__(self, name):
        return getattr(self, name)


class SuggestedSlotTests(unittest.TestCase):
    def test_slot_must_fit_both_windows_and_can_touch_busy_boundaries(self):
        occupied = [{"start": CURRENT.replace(hour=9, minute=30), "end": CURRENT.replace(hour=10)}]
        result = suggested_slots([window(9, 12)], [window(9, 11)], occupied, 30, CURRENT)
        self.assertEqual(result[0], {"start": CURRENT.replace(hour=9), "end": CURRENT.replace(hour=9, minute=30)})
        self.assertEqual(result[1]["start"], CURRENT.replace(hour=10))
        self.assertTrue(all(row["end"] <= CURRENT.replace(hour=11) for row in result))
        self.assertTrue(all(row["end"] <= occupied[0]["start"] or row["start"] >= occupied[0]["end"] for row in result))

    def test_overlapping_windows_deduplicate_and_results_are_chronological(self):
        result = suggested_slots([window(), window(10, 13)], [window(), window(10, 14)], [], 30, CURRENT)
        starts = [row["start"] for row in result]
        self.assertEqual(starts, sorted(set(starts)))

    def test_adjacent_windows_cannot_be_joined_into_an_invalid_longer_slot(self):
        windows = [{"start": CURRENT.replace(hour=9), "end": CURRENT.replace(hour=9, minute=15)},
                   {"start": CURRENT.replace(hour=9, minute=15), "end": CURRENT.replace(hour=9, minute=30)}]
        self.assertEqual(suggested_slots(windows, [window()], [], 30, CURRENT), [])

    def test_results_are_future_bounded_and_timezone_independent(self):
        current = CURRENT.replace(hour=9, minute=1)
        india = timezone(timedelta(hours=5, minutes=30))
        available = {"start": CURRENT.astimezone(india), "end": CURRENT + timedelta(days=60)}
        result = suggested_slots([available], [available], [], 120, current)
        self.assertEqual(len(result), SLOT_LIMIT)
        self.assertEqual(result[0]["start"], current.replace(minute=15))
        self.assertTrue(all(row["start"] > current and row["end"] <= current + timedelta(days=30) for row in result))
        later = {"start": current + timedelta(days=31), "end": current + timedelta(days=32)}
        self.assertEqual(suggested_slots([later], [later], [], 30, current), [])

    def test_full_conflict_and_missing_availability_have_no_suggestions(self):
        self.assertEqual(suggested_slots([window()], [window()], [window()], 30, CURRENT), [])
        self.assertEqual(suggested_slots([], [window()], [], 30, CURRENT), [])


class SchedulingHttpTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.user = {"_id": "owner", "email": "owner@example.com", "email_verified": True}
        app = FastAPI()
        app.include_router(router, prefix="/api")
        app.dependency_overrides[recruitment_db] = lambda: self.db
        app.dependency_overrides[require_user] = lambda: self.user
        self.client = TestClient(app)
        self.clock = patch("app.routes.recruitment_scheduling.now", return_value=CURRENT)
        self.clock.start()

    def tearDown(self):
        self.clock.stop()
        self.client.close()

    def slots(self, query=""):
        return self.client.get("/api/recruitment/bookings/booking/slots?allocation_id=award" + query)

    def calendar(self):
        return self.client.get("/api/recruitment/bookings/booking/calendar")

    def test_suggestions_exclude_candidate_and_expert_conflicts_across_organizations(self):
        for identity in [{"interviewer_id": EXPERT}, {"candidate_email": "candidate@example.com"}]:
            with self.subTest(identity=identity):
                self.db.recruitment_bookings.rows = self.db.recruitment_bookings.rows[:1]
                self.db.recruitment_bookings.rows.append({
                    "_id": "other-company", "status": "offered", **window(), **identity,
                })
                result = self.slots()
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(result.json()["items"], [])
        self.db.recruitment_bookings.rows[-1]["status"] = "cancelled"
        self.assertTrue(self.slots().json()["items"])

    def test_only_verified_independent_hiring_staff_can_suggest_times(self):
        for identity in ["candidate", EXPERT, "viewer", "coordinator", "stranger"]:
            with self.subTest(identity=identity):
                self.user["_id"] = identity
                self.assertIn(self.slots().status_code, {403, 404})
        self.user["_id"] = "owner"
        self.user["email_verified"] = False
        self.assertEqual(self.slots().status_code, 403)

    def test_unapproved_wrong_domain_self_and_affiliated_experts_are_rejected(self):
        expert = self.db.recruitment_professionals.rows[0]
        for update, expected in [({"status": "suspended"}, 409), ({"expertise": ["HR"]}, 422),
                                 ({"email": "candidate@example.com"}, 409)]:
            with self.subTest(update=update):
                previous = copy.deepcopy(expert)
                expert.update(update)
                self.assertEqual(self.slots().status_code, expected)
                expert.clear()
                expert.update(previous)
        for org_id in ["company", "college"]:
            self.db.recruitment_memberships.rows.append({"_id": key(org_id, EXPERT), "active": True})
            self.assertEqual(self.slots().status_code, 409)
            self.db.recruitment_memberships.rows.pop()

    def test_query_bounds_and_current_booking_version_are_explicit(self):
        for query in ["&duration_minutes=0", "&duration_minutes=121", "&duration_minutes=30.5"]:
            self.assertEqual(self.slots(query).status_code, 422)
        result = self.slots().json()
        self.assertEqual(result["booking_version"], 2)
        self.assertEqual(result["timezone"], "UTC")
        self.db.recruitment_bookings.rows[0]["status"] = "evaluated"
        self.assertEqual(self.slots().status_code, 409)

    def test_calendar_is_private_for_confirmed_participants_and_company_only(self):
        for identity in ["owner", "viewer", EXPERT, "candidate"]:
            with self.subTest(identity=identity):
                self.user["_id"] = identity
                result = self.calendar()
                self.assertEqual(result.status_code, 200, result.text)
                content = result.json()["content"]
                self.assertIn("private-room", content)
                self.assertNotIn("candidate@example.com", content)
                self.assertNotIn("ATTENDEE", content)
        self.user["_id"] = "coordinator"
        self.assertEqual(self.calendar().status_code, 403)
        self.user["_id"] = "stranger"
        self.assertEqual(self.calendar().status_code, 404)

    def test_unaccepted_offer_cannot_be_exported_even_by_company_or_proposed_expert(self):
        self.db.recruitment_bookings.rows[0]["status"] = "offered"
        for identity in ["owner", EXPERT, "candidate"]:
            self.user["_id"] = identity
            self.assertEqual(self.calendar().status_code, 409)
        self.db.recruitment_bookings.rows[0]["candidate_user_id"] = None
        self.user.update(_id="candidate", email="candidate@example.com")
        self.assertEqual(self.calendar().status_code, 403)

    def test_cancelled_event_keeps_uid_and_increments_sequence_without_leaking_link(self):
        booking = self.db.recruitment_bookings.rows[0]
        first = self.calendar().json()["content"]
        booking.update(status="cancelled", version=3)
        cancelled = self.calendar().json()["content"]
        self.assertIn("STATUS:CANCELLED", cancelled)
        self.assertIn("SEQUENCE:3", cancelled)
        self.assertEqual(next(line for line in first.splitlines() if line.startswith("UID:")),
                         next(line for line in cancelled.splitlines() if line.startswith("UID:")))
        self.assertNotIn("private-room", cancelled)
        booking.pop("accepted_at")
        self.assertEqual(self.calendar().status_code, 409)

    def test_calendar_uses_utc_escapes_injection_and_folds_unicode_by_octet(self):
        booking = self.db.recruitment_bookings.rows[0]
        booking["job_snapshot"]["title"] = "Role, test; \\\nBEGIN:VALARM\r\n" + "नमस्ते" * 40
        document = calendar_document(booking, CURRENT)
        self.assertIn("DTSTART:20300101T090000Z", document)
        self.assertIn("Role\\, test\\;", document)
        self.assertNotIn("\r\nBEGIN:VALARM", document)
        self.assertTrue(all(len(line.encode("utf-8")) <= 75 for line in document.split("\r\n")))
        self.assertTrue(document.endswith("END:VCALENDAR\r\n"))


if __name__ == "__main__":
    unittest.main()
