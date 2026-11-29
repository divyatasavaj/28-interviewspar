"""Role packs preserve timing, existing callers, and exact-question retries."""
import copy
import unittest

import test_interview_flow as flow_tests
from app.interview_flow import make_questions
from app.interview_options import ROLE_PRESETS
from app.practice_topics import TOPICS
from app.role_practice import ROLE_QUESTIONS, apply_role_questions


class RolePracticeTests(unittest.TestCase):
    setUp = flow_tests.InterviewApiTests.setUp
    tearDown = flow_tests.InterviewApiTests.tearDown
    start = flow_tests.InterviewApiTests.start
    submit = flow_tests.InterviewApiTests.submit

    def test_every_preset_has_distinct_supported_role_scenarios(self):
        self.assertEqual(set(ROLE_QUESTIONS), {role["id"] for role in ROLE_PRESETS})
        for role in ROLE_PRESETS:
            pack = ROLE_QUESTIONS[role["id"]]
            self.assertGreaterEqual(len(pack), 4)
            self.assertEqual(len({prompt for _, prompt in pack}), len(pack))
            self.assertTrue(all(topic is None or topic in TOPICS for topic, _ in pack))
            session = self.start(domain=role["domain"], role_id=role["id"], duration_minutes=30,
                                 response_mode="voice", experience_level="senior")
            stored = self.db.interview_sessions.docs[-1]
            role_questions = [question for question in stored["questions"] if question.get("source") == "role-catalog"]
            self.assertTrue(role_questions, role["id"])
            self.assertTrue(all(question["role_id"] == role["id"] for question in role_questions))
            self.assertTrue(all(question["difficulty"] == "hard" for question in role_questions))
            self.assertEqual(session.get("role_id"), role["id"])
            self.assertEqual(session["target_role"], role["label"])

    def test_role_changes_spoken_content_without_changing_other_rounds(self):
        questions = make_questions("Backend", "technical", coding_practice=True)
        original = copy.deepcopy(questions)
        changed = apply_role_questions(questions, "backend", "mid")
        self.assertEqual([question["id"] for question in changed], [question["id"] for question in original])
        for before, after in zip(original, changed):
            if before["round"] in {"technical", "calibration"}:
                self.assertNotEqual(before["prompt"], after["prompt"])
                self.assertEqual(after["source"], "role-catalog")
            else:
                self.assertEqual(before, after)
        next_pack = apply_role_questions(make_questions("Backend", "technical"), "backend", "mid", variant=1)
        changed_first = next(question for question in changed if question.get("role_id"))
        next_first = next(question for question in next_pack if question.get("role_id"))
        self.assertNotEqual(changed_first["prompt"], next_first["prompt"])

    def test_short_role_interviews_and_combined_tracks_keep_budgets(self):
        for minutes, total in [(10, 4), (15, 6), (30, 10)]:
            session = self.start(domain="Backend", role_id="backend", duration_minutes=minutes)
            self.assertEqual(session["progress"]["total"], total)
            self.assertTrue(any(question.get("role_id") == "backend" for question in self.db.interview_sessions.docs[-1]["questions"]))
        combined = self.start(domain="Backend", role_id="backend", duration_minutes=15, coding_practice=True)
        self.assertTrue(combined["current_question"]["hands_on"])
        stored = self.db.interview_sessions.docs[-1]
        self.assertEqual(len(stored["questions"]), 5)
        self.assertTrue(any(question.get("role_id") == "backend" for question in stored["questions"]))

    def test_explicit_focus_coding_only_and_hr_keep_their_question_sources(self):
        for updates in [{"focus_topic": "sql"}, {"coding_only": True}, {"persona": "hr"}]:
            self.start(domain="Backend", role_id="backend", **updates)
            self.assertFalse(any(question.get("source") == "role-catalog"
                                 for question in self.db.interview_sessions.docs[-1]["questions"]))
        legacy = self.start(domain="Backend")
        expected = make_questions("Backend", "technical")
        stored = self.db.interview_sessions.docs[-1]
        self.assertFalse(any(question.get("role_id") for question in stored["questions"]))
        self.assertEqual(len(stored["questions"]), len(expected))
        self.assertIsNone(legacy.get("role_id"))

    def test_invalid_role_domain_and_exact_retry(self):
        for updates in [{"role_id":"unknown"}, {"domain":"Frontend","role_id":"backend"}]:
            response = self.client.post("/api/interview/start", headers=self.headers,
                                        json={"save_consent":True, **updates})
            self.assertEqual(response.status_code, 400, response.text)
        original = self.start(domain="Backend", role_id="backend", duration_minutes=10)
        question = original["current_question"]
        self.submit(original)
        retry = self.start(domain="Backend", retry_session_id=original["id"], retry_question_id=question["id"])
        self.assertEqual(retry["progress"]["total"], 1)
        self.assertEqual(retry["current_question"]["prompt"], question["prompt"])
        self.assertEqual(retry["current_question"].get("source"), question.get("source"))


if __name__ == "__main__":
    unittest.main()
