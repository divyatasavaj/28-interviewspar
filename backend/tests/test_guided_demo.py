"""The public walkthrough reuses answer feedback without creating account data."""
import unittest
from unittest.mock import patch

import test_interview_flow as flow_tests


class GuidedDemoTests(unittest.TestCase):
    setUp = flow_tests.InterviewApiTests.setUp
    tearDown = flow_tests.InterviewApiTests.tearDown

    def test_public_example_gets_guidance_without_ai_or_persistence(self):
        answer = "On a project I owned the release checklist because handoffs were unclear. I built a shared checklist and tested it with two teammates. The result reduced missed tasks and I learned to ask for feedback earlier."
        with patch("app.interview_flow.request_review") as review:
            response = self.client.post("/api/interview/demo-feedback", json={"answer":answer})
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertIsNone(result["delivery"])
        self.assertIsNone(result["evaluation"]["correctness_score"])
        self.assertIn("example", result["guidance"])
        self.assertEqual(len(self.db.interview_sessions.docs), 0)
        review.assert_not_called()

    def test_demo_rejects_invalid_or_mismatched_observations(self):
        for payload in [
            {"answer":" "}, {"answer":"x" * 12001},
            {"answer":"A project I owned", "video":"data:video/webm;base64,private"},
            {"answer":"A project I owned", "delivery":{"consent":True,"transcript":"different"}},
            {"answer":"A project I owned", "delivery":{"consent":False}},
        ]:
            result = self.client.post("/api/interview/demo-feedback", json=payload)
            self.assertEqual(result.status_code, 422, result.text)

    def test_partial_delivery_stays_unmeasured(self):
        answer = "I built the project because our team needed a faster way to check requests."
        result = self.client.post("/api/interview/demo-feedback", json={
            "answer":answer, "delivery":{"consent":True, "transcript":answer, "transcript_complete":False},
        }).json()
        self.assertIsNone(result["delivery"]["face_presence_percent"])
        self.assertIsNone(result["delivery"]["words_per_minute"])
        self.assertFalse(result["delivery"]["behavior"]["eligible_speech"])
