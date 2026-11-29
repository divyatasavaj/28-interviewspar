"""Short sessions preserve useful rounds, metadata, and existing session behavior."""
import copy
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_interview_flow as flow_tests
from app.interview_flow import DOMAINS, make_questions
from app.interview_options import DURATION_OPTIONS, ROLE_PRESETS, questions_for_duration
from app.practice_topics import TOPICS


class RoleRequestsCollection(flow_tests.Collection):
    def update_one(self, query, update, upsert=False):
        existing = next((doc for doc in self.docs if self.matches(doc, query)), None)
        if existing is None and upsert:
            existing = {**query, **copy.deepcopy(update.get("$setOnInsert", {}))}
            self.docs.append(existing)
        if existing is not None:
            existing.update(copy.deepcopy(update.get("$set", {})))
        return SimpleNamespace(modified_count=int(existing is not None))


class InterviewOptionsTests(unittest.TestCase):
    setUp = flow_tests.InterviewApiTests.setUp
    tearDown = flow_tests.InterviewApiTests.tearDown
    start = flow_tests.InterviewApiTests.start
    submit = flow_tests.InterviewApiTests.submit

    def test_supported_roles_use_catalog_domains_and_topics(self):
        options = self.client.get("/api/interview/domains").json()
        self.assertEqual(options["duration_options"], DURATION_OPTIONS)
        self.assertEqual(options["roles"], ROLE_PRESETS)
        self.assertEqual(len({role["id"] for role in ROLE_PRESETS}), len(ROLE_PRESETS))
        for role in ROLE_PRESETS:
            self.assertIn(role["domain"], DOMAINS)
            if role.get("topic"):
                self.assertIn(role["topic"], TOPICS)

    def test_timed_tracks_are_shorter_and_keep_track_content(self):
        for persona in ("technical", "hr"):
            totals = []
            for minutes in DURATION_OPTIONS:
                session = self.start(persona=persona, duration_minutes=minutes, target_role=" API developer ")
                stored = self.db.interview_sessions.docs[-1]
                totals.append(len(stored["questions"]))
                self.assertEqual(session["duration_minutes"], minutes)
                self.assertEqual(session["target_role"], "API developer")
                self.assertEqual(stored["questions"][-1]["round"], "final")
                self.assertTrue(any(q["round"] == "behavioral" for q in stored["questions"]))
                self.assertTrue(any(q["round"] in {"technical", "calibration"} for q in stored["questions"]))
                report = self.client.get(f'/api/interview/{session["id"]}/feedback', headers=self.headers).json()
                self.assertEqual(report["duration_minutes"], minutes)
                self.assertEqual(report["target_role"], "API developer")
            self.assertLess(totals[0], totals[1])
            self.assertLess(totals[1], totals[2])

    def test_coding_and_combined_have_workable_question_budgets(self):
        for minutes, exercises in [(10, 1), (15, 2), (30, 3)]:
            session = self.start(domain="Backend", coding_only=True, duration_minutes=minutes)
            self.assertEqual(session["progress"]["total"], exercises)
            self.assertTrue(session["current_question"]["hands_on"])
            self.assertTrue(all(q.get("hands_on") for q in self.db.interview_sessions.docs[-1]["questions"]))
        for minutes, total, exercises in [(10, 4, 1), (15, 5, 1), (30, 10, 2)]:
            session = self.start(domain="Backend", coding_practice=True, duration_minutes=minutes)
            questions = self.db.interview_sessions.docs[-1]["questions"]
            self.assertEqual(len(questions), total)
            self.assertEqual(sum(bool(q.get("hands_on")) for q in questions), exercises)
            self.assertEqual(questions[-1]["round"], "final")

    def test_timed_session_does_not_grow_with_an_ai_followup(self):
        session = self.start(domain="Backend", focus_topic="rest-apis", duration_minutes=10, allow_ai=True)
        total = session["progress"]["total"]
        with patch.dict(os.environ, {"GROQ_API_KEY": "synthetic"}), patch(
            "app.interview_flow.request_review", return_value={"correctness_score": 72}
        ), patch("app.routes.interview_flow.followup_prompt") as followup:
            result, _ = self.submit(session)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["progress"]["total"], total)
        followup.assert_not_called()

    def test_legacy_and_exact_retry_behavior_and_validation(self):
        original = make_questions("Backend", "technical")
        self.assertEqual(questions_for_duration(original, None), original)
        session = self.start(domain="Backend", duration_minutes=15)
        question_id = session["current_question"]["id"]
        self.submit(session)
        retry = self.start(domain="Backend", duration_minutes=10, retry_session_id=session["id"], retry_question_id=question_id)
        self.assertEqual(retry["progress"]["total"], 1)
        self.assertEqual(retry["current_question"]["prompt"], session["current_question"]["prompt"])
        for updates in [{"duration_minutes": 0}, {"duration_minutes": 20}, {"target_role": "x" * 121}]:
            result = self.client.post("/api/interview/start", headers=self.headers,
                                      json={"save_consent": True, **updates})
            self.assertEqual(result.status_code, 422)

    def test_role_requests_require_auth_and_deduplicate_per_account(self):
        self.db.role_requests = RoleRequestsCollection()
        body = {"role": " AI   engineer ", "note": "More deployment questions, please."}
        self.assertEqual(self.client.post("/api/interview/role-requests", json=body).status_code, 401)
        first = self.client.post("/api/interview/role-requests", headers=self.headers, json=body)
        self.assertEqual(first.status_code, 201, first.text)
        self.client.post("/api/interview/role-requests", headers=self.headers, json={**body, "role": "ai engineer", "note": "Updated"})
        self.assertEqual(len(self.db.role_requests.docs), 1)
        self.assertEqual(self.db.role_requests.docs[0]["note"], "Updated")
        account = self.client.post("/api/auth/signup", json={
            **flow_tests.POLICY_ACCEPTANCE,
            "name": "Another candidate", "email": "role-request@example.com", "password": "Another-test-pass-872",
        }).json()
        other_headers = {"Authorization": "Bearer " + account["access_token"]}
        self.assertEqual(self.client.post("/api/interview/role-requests", headers=other_headers,
                                         json={"role": "AI engineer", "note": "Another request"}).status_code, 201)
        self.assertEqual(len(self.db.role_requests.docs), 2)
        self.assertEqual(self.db.role_requests.docs[0]["note"], "Updated")
        for invalid in [{"role": " "}, {"role": "x" * 121}, {"role": "AI engineer", "note": "x" * 1001}]:
            self.assertEqual(self.client.post("/api/interview/role-requests", headers=self.headers, json=invalid).status_code, 422)


if __name__ == "__main__":
    unittest.main()
