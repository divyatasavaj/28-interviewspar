"""HTTP regressions against synthetic memory collections; never a live database."""

import copy, io, os, sys, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(
    MONGODB_URL="mongodb://127.0.0.1:27017/interviewspar_test",
    JWT_SECRET="test-only-key-with-sufficient-entropy",
    GROQ_API_KEY="",
    JUDGE0_API_URL="",
)
from bson import ObjectId
from fastapi.testclient import TestClient
import docx
from main import app, requests
from app.database import get_db
from app.policies import TERMS_VERSION, PRIVACY_VERSION

POLICY_ACCEPTANCE = {"accepted_terms": True, "terms_version": TERMS_VERSION, "privacy_version": PRIVACY_VERSION}
from app.interview_flow import make_questions, DOMAINS
from app.coding_practice import CODING_DOMAINS, EXERCISES, practice_exercises
from app.safe_execution import run_problem


class Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, key, direction):
        self.docs.sort(key=lambda d: d[key], reverse=direction < 0)
        return self

    def limit(self, count):
        self.docs = self.docs[:count]
        return self

    def __iter__(self):
        return self

    def __next__(self):
        if not self.docs:
            raise StopIteration
        return self.docs.pop(0)


class Collection:
    def __init__(self):
        self.docs = []

    def matches(self, doc, query):
        return all(doc.get(k) == v for k, v in query.items())

    def find(self, query, projection=None):
        return Cursor([copy.deepcopy(d) for d in self.docs if self.matches(d, query)])

    def find_one(self, query, projection=None):
        return next(iter(self.find(query)), None)

    def insert_one(self, doc):
        doc = copy.deepcopy(doc)
        doc.setdefault("_id", ObjectId())
        self.docs.append(doc)
        return SimpleNamespace(inserted_id=doc["_id"])

    def update_one(self, query, update, **kwargs):
        for d in self.docs:
            if self.matches(d, query):
                d.update(copy.deepcopy(update.get("$set", {})))
                for k, v in update.get("$inc", {}).items():
                    d[k] = d.get(k, 0) + v
                return SimpleNamespace(modified_count=1)
        return SimpleNamespace(modified_count=0)

    def delete_one(self, query):
        self.docs = [d for d in self.docs if not self.matches(d, query)]

    delete_many = delete_one


class InterviewApiTests(unittest.TestCase):
    def test_skill_retry_prioritizes_fresh_coding_exercise(self):
        mixed = self.start(domain="Backend", coding_only=True, response_mode="voice")
        self.assertEqual(mixed["current_question"]["problem_id"], "backend-rate")
        response, _ = self.submit(mixed, answer="", code="function solve(){ return 0; }")
        self.assertEqual(response.status_code, 200)
        retry = self.start(domain="Backend", coding_only=True, coding_topic="rest-apis", response_mode="voice")
        self.assertEqual(retry["current_question"]["problem_id"], "backend-retries")
        self.assertEqual(retry["current_question"]["skill_topic"], "rest-apis")

    def test_focused_spoken_retry_uses_a_fresh_set(self):
        session = self.start(domain="Backend", focus_topic="rest-apis")
        first = set()
        for _ in range(3):
            first.add(session["current_question"]["prompt"])
            session = self.submit(session)[0].json()
        retry = self.start(domain="Backend", focus_topic="rest-apis")
        for _ in range(3):
            self.assertNotIn(retry["current_question"]["prompt"], first)
            retry = self.submit(retry)[0].json()

    def test_coding_only_completes_without_speech(self):
        session = self.start(domain="Frontend", experience_level="junior", coding_only=True, response_mode="voice")
        self.assertEqual(session["progress"]["total"], 2)
        for _ in range(2):
            self.assertTrue(session["current_question"]["hands_on"])
            result, _ = self.submit(session, answer="", code="function solve(){ return []; }")
            self.assertEqual(result.status_code, 200, result.text)
            session = result.json()
        self.assertEqual(session["status"], "completed")
        report = self.client.get(f'/api/interview/{session["id"]}/feedback', headers=self.headers).json()
        self.assertTrue(report["coding_only"])
        self.assertEqual(report["answered"], 2)
        self.assertIsNone(report["delivery_summary"])

    def test_focused_practice_preserves_topic_and_uses_one_opted_in_followup(self):
        session = self.start(domain="Backend", focus_topic="rest-apis", allow_ai=True)
        self.assertEqual(session["progress"]["total"], 3)
        self.assertEqual(session["current_question"]["skill_topic"], "rest-apis")
        with patch.dict(os.environ, {"GROQ_API_KEY": "synthetic"}), patch(
            "app.interview_flow.request_review", return_value={"correctness_score": 72}
        ), patch("app.practice_topics.request_review", return_value={
            "question": "How would you handle a retry after the database committed the original request?"
        }) as followup:
            session = self.submit(session)[0].json()
            self.assertEqual(session["current_question"]["source"], "ai-follow-up")
            self.assertEqual(session["progress"]["total"], 4)
            session = self.submit(session)[0].json()
            self.assertNotEqual(session["current_question"].get("source"), "ai-follow-up")
            followup.assert_called_once()
        self.assertEqual(session["answers"][0]["skill_topic"], "rest-apis")

    def test_recent_graded_skill_can_prioritize_fresh_exercises(self):
        session = self.start(domain="Backend", coding_only=True, response_mode="voice")
        first = session["current_question"]
        self.assertEqual(first["problem_id"], "backend-rate")
        with patch("app.routes.interview_flow.evaluate_code", return_value={
            "source": "isolated-code-tests", "correctness_score": 90, "communication_score": None,
        }):
            session = self.submit(session, answer="", code="function solve(){ return 0; }")[0].json()
        self.assertEqual(session["current_question"]["difficulty"], "hard")
        next_session = self.start(domain="Backend", coding_only=True, response_mode="voice")
        self.assertNotEqual(next_session["current_question"]["problem_id"], first["problem_id"])

    def test_all_supported_domains_have_three_distinct_domain_exercises(self):
        for domain in CODING_DOMAINS:
            with self.subTest(domain=domain):
                self.assertIn(domain, DOMAINS)
                advanced = practice_exercises(domain, "senior", 2)
                early = practice_exercises(domain, "junior", 2)
                self.assertEqual(len({row["id"] for row in advanced}), 3)
                self.assertEqual(len({row["id"] for row in early}), 2)
                self.assertTrue(all(domain in row["domains"] for row in advanced + early))
        self.assertTrue(all(len(row["samples"]) == 2 and len(row["hidden"]) == 3 for row in EXERCISES.values()))

    def test_hands_on_exercises_use_samples_then_grade_and_save_only_counts(self):
        session = self.start(domain="Frontend", experience_level="junior", coding_practice=True,
                             response_mode="voice", allow_ai=True)
        self.assertEqual(session["progress"]["total"], 14)
        question = session["current_question"]
        self.assertEqual((question["type"], question["title"]), ("coding", "Class list builder"))
        self.assertNotIn("hidden", question)
        self.assertEqual(len(question["samples"]), 2)
        payload = {
            "session_id": session["id"], "problem_id": question["problem_id"],
            "code": "def solve(classes): return []", "language": "python",
        }
        submitted = {key: payload[key] for key in ("code", "language")}
        observation = {"consent": True,
                       "camera": {"samples": 10, "face_samples": 8, "centered_samples": 4, "multiple_samples": 0},
                       "focus": {"observed_ms": 20000, "hidden_ms": 1000, "hidden_count": 1}}

        def runner(code, language, cases, **options):
            results = [{"passed": i < 2, "actual": "private-result"} for i, _ in enumerate(cases)]
            return {"status": "evaluated", "passed": 2, "total": len(results), "results": results}

        with patch("app.coding_practice.execute_cases", side_effect=runner) as execute, patch(
            "app.coding_practice.review_code", return_value="Handle repeated class names."
        ) as review:
            samples = self.client.post("/api/code/run", headers=self.headers, json=payload)
            self.assertEqual(samples.status_code, 200, samples.text)
            self.assertEqual(execute.call_args.args[2], question["samples"])
            invalid, _ = self.submit(session, answer="spoken instead", **submitted)
            self.assertEqual(invalid.status_code, 422)
            response, body = self.submit(session, answer="", coding_observation=observation, **submitted)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(len(execute.call_args.args[2]), 5)
            self.assertEqual(execute.call_args.args[2][:2], question["samples"])
            retry = self.client.post("/api/interview/answer", headers=self.headers, json=body)
            self.assertEqual(retry.status_code, 200)
            self.assertEqual(execute.call_count, 2)
            review.assert_called_once()
            self.assertNotIn("private-result", retry.text)
            self.assertNotIn("results", retry.json()["answers"][0]["evaluation"]["code_result"])

        saved = response.json()["answers"][0]["evaluation"]
        self.assertEqual((saved["correctness_score"], saved["communication_score"]), (40, None))
        self.assertEqual(saved["code_result"]["hidden_passed"], 0)
        self.assertEqual(saved["coding_observation"]["face_presence_percent"], 80)
        self.assertEqual(saved["coding_observation"]["page_visible_percent"], 95)
        self.assertEqual(saved["ai_review"], "Handle repeated class names.")
        self.assertNotEqual(response.json()["current_question"]["problem_id"], question["problem_id"])
        stale = self.client.post("/api/code/run", headers=self.headers, json=payload)
        self.assertEqual(stale.status_code, 409)
        report = self.client.get(f'/api/interview/{session["id"]}/feedback', headers=self.headers).json()
        self.assertEqual(report["answered"], 1)
        self.assertEqual(report["round_scores"]["coding"]["correctness_score"], 40)
        self.assertIsNone(report["overall_score"])
        self.assertIsNone(report["delivery_summary"])

    def test_coding_outage_is_unscored_and_three_exercises_lead_into_speech(self):
        session = self.start(domain="Data Science", coding_practice=True, response_mode="voice")
        self.assertEqual(session["progress"]["total"], 15)
        first = session["current_question"]
        self.assertEqual(first["title"], "Binary confusion counts")
        with patch("app.coding_practice.review_code") as review:
            response, _ = self.submit(session, answer="", code="function solve() { return []; }")
            review.assert_not_called()
        self.assertEqual(response.status_code, 200, response.text)
        session = response.json()
        self.assertIsNone(session["answers"][0]["evaluation"]["correctness_score"])
        self.assertEqual(session["answers"][0]["evaluation"]["code_result"]["status"], "unavailable")
        for _ in range(2):
            self.assertTrue(session["current_question"]["hands_on"])
            session = self.submit(session, skipped=True)[0].json()
        self.assertEqual(session["current_round"], "screening")
        response, _ = self.submit(session, answer="", code="function solve() {}")
        self.assertEqual(response.status_code, 422)

    def test_hands_on_is_off_for_unsupported_tracks(self):
        for selection in ({"persona": "hr"}, {"domain": "Product Management"}):
            response = self.client.post(
                "/api/interview/start", headers=self.headers,
                json={"save_consent": True, "coding_practice": True, **selection},
            )
            self.assertEqual(response.status_code, 400)

    def test_experience_and_rotation_change_new_voice_sessions(self):
        def reach_round(session, name):
            while session["current_round"] != name:
                response, _ = self.submit(session, skipped=True)
                self.assertEqual(response.status_code, 200, response.text)
                session = response.json()
            return session

        first = self.start(experience_level="intern", response_mode="voice")
        second = self.start(experience_level="senior", response_mode="voice")
        first = reach_round(first, "technical")
        second = reach_round(second, "technical")
        easy, hard = first["current_question"], second["current_question"]
        self.assertEqual((easy["difficulty"], hard["difficulty"]), ("easy", "hard"))
        self.assertIn("simple example", easy["prompt"])
        self.assertIn("trade-off", hard["prompt"])
        self.assertNotEqual(easy["prompt"].split("?")[0], hard["prompt"].split("?")[0])
        first_problem = reach_round(first, "coding")["current_question"]
        second_problem = reach_round(second, "coding")["current_question"]
        self.assertNotEqual(first_problem["problem_id"], second_problem["problem_id"])
        self.assertIn("Compare two approaches", second_problem["prompt"])
        saved = self.client.get(f'/api/interview/{first["id"]}', headers=self.headers)
        self.assertEqual(saved.json()["current_question"], first_problem)

    def test_delivery_observations_persist_with_owned_answer_and_report(self):
        from test_delivery import observed
        session = self.start()
        response, body = self.submit(session, delivery=observed())
        self.assertEqual(response.status_code, 200, response.text)
        saved = response.json()['answers'][0]['evaluation']['delivery']
        self.assertEqual(saved['filler_count'], 2)
        self.assertEqual(saved['behavior']['attention_cue_percent'], 72)
        retry = self.client.post('/api/interview/answer', headers=self.headers, json=body)
        self.assertEqual(len(retry.json()['answers']), 1)
        report = self.client.get('/api/interview/'+session['id']+'/feedback', headers=self.headers).json()
        self.assertEqual(report['delivery_summary']['spoken_answers'], 1)
        self.assertEqual(report['qa_pairs'][0]['evaluation']['delivery'], saved)
        self.assertEqual(self.client.get('/api/interview/'+session['id']+'/feedback').status_code, 401)

    def test_voice_interview_accepts_only_recognized_speech_and_retries(self):
        from test_delivery import observed
        session=self.start(response_mode='voice')
        response,_=self.submit(session)
        self.assertEqual(response.status_code,422)
        data=observed()
        response,_=self.submit(session,answer='Typed replacement',delivery=data)
        self.assertEqual(response.status_code,422)
        response,body=self.submit(session,answer=data['transcript'],delivery=data)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['answers'][0]['answer'],data['transcript'])
        retry=self.client.post('/api/interview/answer',headers=self.headers,json=body)
        self.assertEqual(len(retry.json()['answers']),1)

    def test_voice_technical_track_finishes_without_code_execution(self):
        from test_delivery import observed
        session=self.start(response_mode='voice')
        found=False
        with patch('app.routes.interview_flow.run_problem') as execute:
            while session['current_question']:
                if session['current_question']['round']=='coding':
                    found=True
                    self.assertEqual(session['current_question']['type'],'spoken')
                    self.assertIn('Explain your algorithm aloud',session['current_question']['prompt'])
                data=observed()
                response,_=self.submit(session,answer=data['transcript'],delivery=data)
                self.assertEqual(response.status_code,200,response.text)
                session=response.json()
            execute.assert_not_called()
        self.assertTrue(found)
        self.assertEqual(session['status'],'completed')

    def test_legacy_session_voice_upgrade_is_owned_idempotent_and_preserves_answers(self):
        session=self.start()
        response,_=self.submit(session)
        session=response.json()
        path='/api/interview/'+session['id']+'/voice'
        self.assertEqual(self.client.post(path).status_code,401)
        response=self.client.post(path,headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        upgraded=response.json()
        self.assertEqual(upgraded['response_mode'],'voice')
        self.assertEqual(upgraded['answers'],session['answers'])
        self.assertEqual(upgraded['version'],session['version']+1)
        self.assertEqual(self.client.post(path,headers=self.headers).json()['version'],upgraded['version'])

    def test_invalid_delivery_is_rejected_and_skip_has_no_delivery(self):
        from test_delivery import observed
        session = self.start()
        response, _ = self.submit(session, delivery=observed(consent=False))
        self.assertEqual(response.status_code, 422)
        response, _ = self.submit(session, skipped=True, delivery=observed())
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('delivery', response.json()['answers'][0]['evaluation'])
        report = self.client.get('/api/interview/'+session['id']+'/feedback', headers=self.headers).json()
        self.assertIsNone(report['delivery_summary'])

    def test_concurrent_voice_upgrade_returns_the_winning_session(self):
        session = self.start()
        update = self.db.interview_sessions.update_one
        def concurrent_upgrade(query, patch):
            update(query, patch)  # Another request wins the same transition.
            return SimpleNamespace(modified_count=0)
        with patch.object(self.db.interview_sessions, 'update_one', side_effect=concurrent_upgrade):
            response = self.client.post('/api/interview/'+session['id']+'/voice', headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['response_mode'], 'voice')
        self.assertEqual(response.json()['version'], session['version']+1)

    def test_profile_reads_do_not_consume_credential_attempt_budget(self):
        for _ in range(35):
            response = self.client.get("/api/auth/me", headers=self.headers)
            self.assertEqual(response.status_code, 200)
        response = self.client.post(
            "/api/auth/login",
            json={"email": "candidate@example.com", "password": "Test-only-pass-824"},
        )
        self.assertEqual(response.status_code, 200)

    def test_shared_network_users_have_independent_bounded_api_budgets(self):
        from app.auth import create_access_token
        requests.clear()
        for _ in range(120):
            self.assertEqual(self.client.get("/api/auth/me", headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers=self.headers).status_code, 429)
        other = {"Authorization": "Bearer "+create_access_token(str(ObjectId()))}
        self.assertEqual(self.client.get("/api/health", headers=other).status_code, 200)
        # An invalid signature cannot choose a trusted user budget.
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": "Bearer forged"}).status_code, 401)

    def test_credential_attempt_limit_is_retained(self):
        requests.clear()
        for _ in range(30):
            response = self.client.post("/api/auth/login", json={})
            self.assertEqual(response.status_code, 422)
        response = self.client.post("/api/auth/login", json={})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "60")

    def test_skipping_does_not_create_evaluation_or_report_weaknesses(self):
        session = self.start()
        with patch("app.routes.interview_flow.evaluate_answer") as evaluate:
            response, _ = self.submit(session, answer="", skipped=True)
            self.assertEqual(response.status_code, 200)
            evaluate.assert_not_called()
        report = self.client.get(
            "/api/interview/" + session["id"] + "/feedback", headers=self.headers
        ).json()
        self.assertEqual(report["weaknesses"], [])
        self.assertIsNone(report["overall_score"])

    def test_communication_alone_does_not_increase_technical_difficulty(self):
        session = self.start()
        while session["current_round"] != "technical":
            session = self.submit(session)[0].json()
        answer = (
            "For example I built a project because it mattered and the result improved. "
            * 5
        )
        session = self.submit(session, answer=answer)[0].json()
        self.assertEqual(session["current_question"]["difficulty"], "medium")
        self.assertNotIn("technical", session["ability"])

    def test_password_change_cannot_overwrite_a_concurrent_revocation(self):
        previous_hash = self.db.users.docs[0]["hashed_password"]

        def revoke(*args):
            self.db.users.docs[0]["token_version"] += 1
            return True

        with patch("app.routes.auth.verify_password", side_effect=revoke):
            response = self.client.post(
                "/api/auth/change-password",
                headers=self.headers,
                json={
                    "old_password": "old-password",
                    "new_password": "New-test-password-321",
                },
            )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.db.users.docs[0]["hashed_password"], previous_hash)

    def setUp(self):
        self.db = SimpleNamespace(
            **{
                name: Collection()
                for name in [
                    "users",
                    "resumes",
                    "interview_sessions",
                    "resume_assessments",
                    "integrity_logs",
                    "recruitment_memberships",
                    "recruitment_organizations",
                    "recruitment_professionals",
                    "recruitment_invitations",
                    "recruitment_bookings",
                    "recruitment_students",
                ]
            }
        )
        app.dependency_overrides[get_db] = lambda: self.db
        requests.clear()
        self.client = TestClient(app)
        response = self.client.post(
            "/api/auth/signup",
            json={
                **POLICY_ACCEPTANCE,
                "name": "Synthetic Candidate",
                "email": "candidate@example.com",
                "password": "Test-only-pass-824",
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.headers = {"Authorization": "Bearer " + response.json()["access_token"]}

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()

    def start(self, **extra):
        response = self.client.post(
            "/api/interview/start",
            headers=self.headers,
            json={"save_consent": True, **extra},
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def submit(self, session, **extra):
        body = {
            "session_id": session["id"],
            "question_id": session["current_question"]["id"],
            "version": session["version"],
            "request_id": str(ObjectId()),
            "answer": "For example, I built a project because users needed reliable access. The result reduced failures by 20%.",
            **extra,
        }
        return (
            self.client.post("/api/interview/answer", headers=self.headers, json=body),
            body,
        )

    def test_complete_every_round_and_report(self):
        session = self.start()
        seen = []
        while session["status"] == "active":
            question = session["current_question"]
            self.assertNotIn(question["id"], seen)
            seen.append(question["id"])
            result, _ = self.submit(
                session,
                code=(
                    "function solve(nums,target) { return []; }"
                    if question["type"] == "coding"
                    else ""
                ),
            )
            self.assertEqual(result.status_code, 200, result.text)
            session = result.json()
        report = self.client.get(
            f"/api/interview/{session['id']}/feedback", headers=self.headers
        ).json()
        self.assertEqual(report["answered"], report["total"])
        self.assertGreater(len(seen), 10)
        self.assertIn("behavioral", report["round_scores"])
        self.assertIn("final", report["round_scores"])
        self.assertIsNone(report["round_scores"]["technical"]["correctness_score"])
        self.assertEqual(
            self.client.get("/api/interview/sessions", headers=self.headers).json()[0][
                "id"
            ],
            session["id"],
        )

    def test_history_is_a_summary_without_transcripts(self):
        session = self.start()
        self.submit(session)
        history = self.client.get(
            "/api/interview/sessions", headers=self.headers
        ).json()
        self.assertNotIn("answers", history[0])
        self.assertNotIn("current_question", history[0])
        self.assertIsInstance(history[0]["overall_score"], int)
        detail = self.client.get(
            "/api/interview/" + session["id"], headers=self.headers
        ).json()
        self.assertEqual(len(detail["answers"]), 1)

    def test_duplicate_and_stale_submissions(self):
        session = self.start()
        first, body = self.submit(session)
        duplicate = self.client.post(
            "/api/interview/answer", headers=self.headers, json=body
        )
        self.assertEqual(duplicate.json()["version"], first.json()["version"])
        body["request_id"] = str(ObjectId())
        self.assertEqual(
            self.client.post(
                "/api/interview/answer", headers=self.headers, json=body
            ).status_code,
            409,
        )

    def test_ownership_and_authentication(self):
        session = self.start()
        other = self.client.post(
            "/api/auth/signup",
            json={
                **POLICY_ACCEPTANCE,
                "name": "Other",
                "email": "other@example.com",
                "password": "Other-pass-825",
            },
        ).json()
        headers = {"Authorization": "Bearer " + other["access_token"]}
        for suffix in ["", "/feedback"]:
            self.assertEqual(
                self.client.get(
                    "/api/interview/" + session["id"] + suffix, headers=headers
                ).status_code,
                404,
            )
        self.assertEqual(
            self.client.post(
                "/api/interview/" + session["id"] + "/complete", headers=headers
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(
                "/api/interview/" + session["id"], headers=headers
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                "/api/interview/start", json={"save_consent": True}
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                "/api/code/run",
                json={
                    "session_id": session["id"],
                    "problem_id": "two-sum",
                    "language": "python",
                    "code": "print(1)",
                },
            ).status_code,
            401,
        )

    def test_consent_skip_delete(self):
        self.assertEqual(
            self.client.post(
                "/api/interview/start", headers=self.headers, json={}
            ).status_code,
            400,
        )
        session = self.start(persona="hr")
        self.assertEqual(self.submit(session, answer=" ")[0].status_code, 422)
        self.assertEqual(
            self.submit(session, answer="", skipped=True)[0].status_code, 200
        )
        self.assertEqual(
            self.client.delete(
                "/api/interview/" + session["id"], headers=self.headers
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                "/api/interview/" + session["id"], headers=self.headers
            ).status_code,
            404,
        )

    def test_password_and_logout_revocation(self):
        response = self.client.post(
            "/api/auth/change-password",
            headers=self.headers,
            json={
                "old_password": "Test-only-pass-824",
                "new_password": "New-test-pass-827",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            self.client.get("/api/auth/me", headers=self.headers).status_code, 401
        )
        new_headers = {"Authorization": "Bearer " + response.json()["access_token"]}
        self.assertEqual(
            self.client.get("/api/auth/me", headers=new_headers).status_code, 200
        )
        self.client.post("/api/auth/logout", headers=new_headers)
        self.assertEqual(
            self.client.get("/api/auth/me", headers=new_headers).status_code, 401
        )

    def test_blank_name_and_wrong_current_password(self):
        self.assertEqual(
            self.client.post(
                "/api/auth/signup",
                json={
                    **POLICY_ACCEPTANCE,
                    "name": "  ",
                    "email": "blank@example.com",
                    "password": "Synthetic-pass-123",
                },
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.put(
                "/api/auth/profile", headers=self.headers, json={"name": "  "}
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.post(
                "/api/auth/change-password",
                headers=self.headers,
                json={"old_password": "wrong", "new_password": "Synthetic-pass-123"},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/api/auth/me", headers=self.headers).status_code, 200
        )

    def test_resume_upload_delete_and_question_context(self):
        document = docx.Document()
        for text in [
            "SYNTHETIC CANDIDATE",
            "SKILLS",
            "Python, React, SQL",
            "PROJECTS",
            "Inventory Dashboard",
            "Built a React dashboard using SQL and Python to display inventory data.",
            "EDUCATION",
            "BSc Computer Science",
        ]:
            document.add_paragraph(text)
        buffer = io.BytesIO()
        document.save(buffer)
        files = {
            "file": (
                "resume.docx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        }
        self.assertEqual(
            self.client.post(
                "/api/resume/upload", headers=self.headers, files=files
            ).status_code,
            400,
        )
        response = self.client.post(
            "/api/resume/upload",
            headers={**self.headers, "X-Data-Consent": "true"},
            files=files,
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(
            self.client.get("/api/auth/me", headers=self.headers).json()[
                "resume_status"
            ],
            "present",
        )
        session = self.start()
        stored = self.db.interview_sessions.find_one({"_id": ObjectId(session["id"])})
        self.assertTrue(any(q.get("source") == "resume" for q in stored["questions"]))
        self.assertEqual(
            self.client.delete("/api/resume/", headers=self.headers).status_code, 200
        )
        self.assertEqual(
            self.client.get("/api/resume/latest", headers=self.headers).status_code, 404
        )

    def test_conflicting_routes_are_retired(self):
        for path in [
            "/api/questions/",
            "/api/answers/capture-code",
            "/api/interview/v2/start",
            "/api/video/analyze-frame",
        ]:
            self.assertIn(
                self.client.post(path, headers=self.headers, json={}).status_code,
                [404, 405],
            )


class PureFlowTests(unittest.TestCase):
    def test_hr_calibration_never_receives_technical_correctness(self):
        from app.interview_flow import evaluate_answer

        question = make_questions("Software Engineering", "hr")[2]
        with patch.dict(os.environ, {"GROQ_API_KEY": "synthetic-test-key"}), patch(
            "groq.Groq"
        ) as groq:
            groq.return_value.chat.completions.create.return_value = SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content='{"correctness_score":99,"feedback":"Synthetic feedback"}'
                        )
                    )
                ]
            )
            result = evaluate_answer(question, "A behavioral example", allow_ai=True)
        self.assertIsNone(result["correctness_score"])

    def test_hr_track_uses_behavioral_calibration(self):
        questions = make_questions("Software Engineering", "hr")
        self.assertIn("background", questions[2]["prompt"])
        self.assertFalse(any(q["round"] in ("technical", "coding") for q in questions))

    def test_all_domains_have_unique_complete_rounds(self):
        for domain in DOMAINS:
            questions = make_questions(domain, "technical")
            self.assertEqual(len(questions), len(set(q["id"] for q in questions)))
            self.assertEqual(len(questions), len(set(q["prompt"] for q in questions)))
            self.assertEqual(questions[-1]["round"], "final")

    def test_code_never_runs_locally(self):
        with patch.dict(os.environ, {"JUDGE0_API_URL": ""}), patch(
            "subprocess.run"
        ) as execute:
            self.assertEqual(
                run_problem("two-sum", 'raise RuntimeError("must not run")', "python")[
                    "status"
                ],
                "unavailable",
            )
            execute.assert_not_called()

    def test_fluency_empty_and_punctuation(self):
        from app.fluency import compute_fluency_score

        self.assertEqual(compute_fluency_score("")["score"], 0)
        self.assertEqual(
            compute_fluency_score("This is complete.")["grammar_errors"], 0
        )

    def test_classifier_preserves_zero_and_seconds(self):
        from app.ml_service import predict

        result = predict(
            {
                "answer_text": "A short answer",
                "fluency_score": 0,
                "response_latency": 2.5,
            }
        )
        self.assertEqual(result["features"]["fluency_score"], 0)
        self.assertEqual(result["features"]["response_latency"], 2.5)
        self.assertNotEqual(result["label"], "resume-gap")


if __name__ == "__main__":
    unittest.main()
