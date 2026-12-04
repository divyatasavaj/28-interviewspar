"""Personal demo fixtures remain valid, useful and honest without providers."""
import os
os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017")
os.environ.setdefault("JWT_SECRET", "demo-practice-test-secret")

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from bson import ObjectId

from app.demo_data.practice import DEMO_SEED, seed_practice, write_resume_fixture
from app.interview_flow import compile_report
from app.resume_intelligence.assessment_schemas import ResumeAssessment
from app.resume_intelligence.parser import extract_document
from app.resume_intelligence.schemas import ResumeAnalysis
from app.skill_progress import summarize_skills


class Cursor:
    def __init__(self, rows):
        self.rows = rows

    def sort(self, spec, direction=None):
        for key, order in reversed(spec if isinstance(spec, list) else [(spec, direction)]):
            self.rows.sort(key=lambda row: row.get(key), reverse=order < 0)
        return self

    def limit(self, size):
        self.rows = self.rows[:size]
        return self

    def __iter__(self):
        return iter(self.rows)

    def __next__(self):
        if not self.rows:
            raise StopIteration
        return self.rows.pop(0)


class Collection:
    def __init__(self):
        self.rows = []

    def find(self, query):
        return Cursor([deepcopy(row) for row in self.rows if all(row.get(key) == value for key, value in query.items())])

    def find_one(self, query):
        return next(iter(self.find(query)), None)

    def update_one(self, query, change, upsert=False):
        row = next((row for row in self.rows if all(row.get(key) == value for key, value in query.items())), None)
        if row is None:
            if not upsert:
                return SimpleNamespace(modified_count=0)
            row = {"_id": ObjectId(), **deepcopy(query), **deepcopy(change.get("$setOnInsert", {}))}
            self.rows.append(row)
        row.update(deepcopy(change.get("$set", {})))
        return SimpleNamespace(modified_count=1)


class Database:
    def __init__(self):
        self.collections = {}

    def __getattr__(self, name):
        return self.collections.setdefault(name, Collection())


class DemoPracticeTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.users = {role: {"_id": ObjectId(), "name": "Demo " + role.title(), "email": "demo." + role + "@example.com"}
                      for role in ["student", "candidate"]}
        self.db.users.rows.extend(deepcopy(list(self.users.values())))
        self.now = datetime(2026, 11, 30, 10, tzinfo=timezone.utc)

    def seed(self):
        with patch("app.safe_execution.execute_cases", side_effect=AssertionError("No provider calls while seeding")), patch(
                "app.groq_review.request_review", side_effect=AssertionError("No AI calls while seeding")):
            return seed_practice(self.db, self.users, self.now)

    def test_history_renders_and_spoken_progress_has_comparable_attempts(self):
        summary = self.seed()
        self.assertEqual(summary["completed_practice_sessions"], 6)
        self.assertEqual(summary["active_practice_sessions"], 1)
        student_rows = sorted((row for row in self.db.interview_sessions.rows if row["user_id"] == str(self.users["student"]["_id"])),
                              key=lambda row: row["created_at"], reverse=True)
        for session in student_rows:
            report = compile_report(session)
            self.assertEqual(session["demo_seed"], DEMO_SEED)
            self.assertNotIn("DEMO", session["target_role"])
            self.assertTrue(report["qa_pairs"] or session["status"] == "active")
        progress = summarize_skills(student_rows)
        self.assertTrue(any(row["topic"] == "sql" and row["previous"] is not None for row in progress))
        self.assertTrue(any(row["topic"] == "behavioral" and row["previous"] is not None for row in progress))

    def test_coding_examples_never_claim_unperformed_execution(self):
        self.seed()
        coding = [row for session in self.db.interview_sessions.rows for row in session["answers"] if row["hands_on"]]
        self.assertTrue(coding)
        for row in coding:
            evaluation = row["evaluation"]
            self.assertIsNone(evaluation["correctness_score"])
            self.assertNotEqual(evaluation["code_result"]["status"], "evaluated")
            self.assertIn("No code was executed", evaluation["feedback"])
        self.assertFalse(any(row["method"] == "Test pass rate" for row in summarize_skills(self.db.interview_sessions.rows)))

    def test_resume_and_both_assessment_modes_validate(self):
        summary = self.seed()
        ResumeAnalysis.model_validate(self.db.resumes.rows[0]["analysis"])
        self.assertEqual(len(summary["assessment_ids"]), 2)
        self.assertEqual(len(self.db.resumes.rows), 2)
        self.assertEqual({row["user_id"] for row in self.db.resumes.rows}, {str(person["_id"]) for person in self.users.values()})
        assessments = [ResumeAssessment.model_validate(row) for row in self.db.resume_assessments.rows]
        self.assertEqual({str(row.assessment_mode.value) for row in assessments}, {"role", "job_description"})
        self.assertTrue(all(row.score_explanation.startswith("Sample comparison") for row in assessments))
        self.assertTrue(all("Fictional local sample" in row.limitations[0] for row in assessments))

    def test_plan_bookmarks_reminders_and_repeated_seed_have_consistent_references(self):
        self.seed()
        before = {key: len(collection.rows) for key, collection in self.db.collections.items()}
        self.seed()
        self.assertEqual(before, {key: len(collection.rows) for key, collection in self.db.collections.items()})
        preparation = self.db.users.find_one({"_id": self.users["student"]["_id"]})["preparation"]
        self.assertFalse(preparation["reminder"]["enabled"])
        self.assertTrue(preparation["plan"]["tasks"])
        bookmark = next(iter(preparation["bookmarks"].values()))
        session = self.db.interview_sessions.find_one({"_id": ObjectId(bookmark["session_id"])})
        self.assertTrue(any(row["question_id"] == bookmark["question_id"] for row in session["answers"]))

    def test_uploadable_docx_contains_only_explicitly_synthetic_content(self):
        with TemporaryDirectory() as directory:
            path = write_resume_fixture(directory)
            document = extract_document(path.name,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document", Path(path).read_bytes())
        self.assertIn("Arjun Mehta", document.text)
        self.assertIn("Fictional sample resume", document.text)
        self.assertIn("Python", document.text)


if __name__ == "__main__":
    unittest.main()
