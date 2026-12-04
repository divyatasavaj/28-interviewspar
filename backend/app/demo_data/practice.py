"""Offline, explicitly synthetic examples for personal practice modules.

The launcher owns database isolation and account creation. This builder never
contacts AI, speech, mail, market-data, or code-execution providers.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from bson import ObjectId
from docx import Document

from app.coding_practice import EXERCISES
from app.interview_flow import make_questions
from app.resume_intelligence.assessment_service import (
    create_job_description_assessment, create_role_assessment,
)
from app.resume_intelligence.parser import (
    analyze_extracted_document, build_resume_summary, extract_document,
    to_legacy_parsed_data,
)

DEMO_SEED = "interviewspar_demo_v1"
DEMO_NOTE = "Fictional local sample. Coaching scores are illustrative; they are not measured interview results, AI reviews, or hiring predictions."
RESUME_FILENAME = "Arjun_Mehta_Resume.docx"
RESUME_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
RESUME_PARAGRAPHS = [
    ("title", "Arjun Mehta"),
    ("paragraph", "student@example.com | Ahmedabad, Gujarat | https://example.com/arjun-mehta"),
    ("heading", "Profile"),
    ("paragraph", "Final-year computer science student with hands-on Python, SQL and React projects. Seeking a junior backend developer role focused on reliable APIs and clear documentation."),
    ("heading", "Skills"),
    ("paragraph", "Python, JavaScript, SQL, PostgreSQL, React, FastAPI, REST APIs, Git, unit testing"),
    ("heading", "Projects"),
    ("paragraph", "Campus Library API"),
    ("paragraph", "Built a Python and FastAPI REST API with PostgreSQL for book loans, input validation, and authorization. Wrote unit tests for normal requests, expired loans, and duplicate submissions. Tested with a dataset of 500 book records."),
    ("paragraph", "Study Planner"),
    ("paragraph", "Developed a React and JavaScript interface with accessible forms, reusable components, and SQL-backed progress reports. Added Git-based review and a documented setup guide."),
    ("heading", "Experience"),
    ("paragraph", "Backend Intern | Cedar Learning Labs | June 2026 – August 2026"),
    ("paragraph", "Implemented request validation for Python API endpoints, investigated slow SQL queries and added regression tests for duplicate submissions and missing input."),
    ("heading", "Education"),
    ("paragraph", "Bachelor of Technology in Computer Science | Riverdale Institute of Technology | 2023 – 2027"),
    ("paragraph", "Coursework: data structures, algorithms, database management, operating systems, and software engineering."),
    ("paragraph", "Fictional sample resume for local product review. Names, education and work history are illustrative."),
]
JOB_DESCRIPTION = """JOB DESCRIPTION — fictional local sample.
Junior Backend Developer at Nexa Technologies.
Required skills: Python, SQL, PostgreSQL, REST APIs, Git, and unit testing.
Build API endpoints, validate requests, model relational data, and explain
transactions and idempotency. Work with the team to review pull requests.
Preferred skills: Docker, Kubernetes, and Redis. Communicate design trade-offs
using concrete examples. This is a synthetic role and not a real vacancy.
"""


def _resume_bytes(name="Arjun Mehta", email="student@example.com"):
    document = Document()
    document.core_properties.title = "Arjun Mehta — sample resume"
    document.core_properties.author = "IntroSpace local sample"
    document.core_properties.subject = DEMO_NOTE
    for kind, text in RESUME_PARAGRAPHS:
        text = text.replace("Arjun Mehta", name).replace("student@example.com", email).replace("/arjun-mehta", "/" + name.casefold().replace(" ", "-"))
        if kind == "title":
            document.add_heading(text, level=0)
        elif kind == "heading":
            document.add_heading(text, level=1)
        else:
            document.add_paragraph(text)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def write_resume_fixture(directory, *, name="Arjun Mehta", email="student@example.com", filename=RESUME_FILENAME):
    """Write a real uploadable DOCX with fictional content only."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / filename
    target.write_bytes(_resume_bytes(name, email))
    return target


def _object_id(when, label):
    time_prefix = str(ObjectId.from_datetime(when))[:8]
    return ObjectId(time_prefix + sha256(label.encode()).hexdigest()[:16])


def _put_example(collection, document, identity):
    """Repeat runs leave edited fixtures intact; the launcher offers reset."""
    collection.update_one(identity, {"$setOnInsert": document}, upsert=True)
    return collection.find_one(identity)


def _evaluation(answer, score):
    return {
        "communication_score": score,
        "correctness_score": None,
        "source": "demo-structure-cues",
        "feedback": "Sample coaching feedback: " + (
            "The example explains your action, reasoning, and result. Keep the response concise."
            if score >= 75 else "Add your own action, one reason for the decision, and a concrete outcome."
        ),
        "evidence": {"demo": True, "word_count": len(answer.split()), "has_example": True,
                     "has_reasoning": score >= 75, "has_outcome": score >= 75},
        "code_result": None, "delivery": None, "mistake_tag": None,
    }


def practice_session(user, when, key, questions, *, persona, domain, answers=None, score=60, active=False):
    """Build runtime-compatible history while preserving honest evidence labels."""
    questions = deepcopy(questions)
    rows = []
    for index, question in enumerate(questions if not active else []):
        response = (answers or [])[index % len(answers)] if answers else (
            "I built a small API for our class project. I validated inputs and checked the database query because duplicate records caused confusing results."
        )
        coding = question.get("hands_on", False)
        evaluation = _evaluation(response, score)
        code = ""
        if coding:
            code = CODING_SOLUTIONS.get(question["problem_id"], question["starter_code"]["javascript"])
            exercise = EXERCISES[question["problem_id"]]
            evaluation.update(communication_score=None, source="demo-saved-example",
                feedback="Saved solution example. No code was executed while seeding; retry this question to run real tests.",
                code_result={"status": "demo-saved-example", "passed": None,
                    "total": len(exercise["samples"]) + len(exercise["hidden"]),
                    "sample_total": len(exercise["samples"]), "hidden_total": len(exercise["hidden"]),
                    "message": "Saved example: no execution or correctness score was generated."},
                coding_observation=None, ai_status="not_requested")
        rows.append({"question_id": question["id"], "question": question["prompt"],
            "round": question["round"], "hands_on": coding, "skill_topic": question.get("skill_topic"),
            "answer": "" if coding else response, "code": code, "language": "javascript",
            "skipped": False, "request_id": sha256((key + str(index)).encode()).hexdigest(),
            "latency_ms": 35000 + index * 5000, "evaluation": evaluation,
            "submitted_at": (when + timedelta(minutes=index + 1)).isoformat()})
    coding = any(question.get("hands_on") for question in questions)
    return {"_id": _object_id(when, str(user["_id"]) + key),
        "user_id": str(user["_id"]), "engine_version": 2, "name": user["name"],
        "target_role": ("Coding practice" if coding else "Behavioral practice" if persona == "hr" else "Backend practice"),
        "role_id": None, "domain": domain, "duration_minutes": 15,
        "experience": "Student preparing for a junior developer role", "experience_level": "junior",
        "question_variant": 0, "persona": persona, "mode": "practice", "response_mode": "voice",
        "coding_practice": coding, "coding_only": coding, "focus_topic": "sql" if domain == "Backend" else None,
        "questions": questions, "answers": rows, "index": 0 if active else len(questions),
        "version": 0 if active else len(rows), "ability": {}, "status": "active" if active else "completed",
        "save_consent": True, "allow_ai": False, "created_at": when.isoformat(),
        **({"completed_at": (when + timedelta(minutes=10)).isoformat()} if not active else {}),
        "demo_seed": DEMO_SEED, "demo_key": key, "demo_notice": DEMO_NOTE}


CODING_SOLUTIONS = {
    "qa-ranges": "function solve(covered, limit) {\n  const ranges = [];\n  let start = 1;\n  for (const id of covered) {\n    if (start < id) ranges.push([start, id - 1]);\n    start = id + 1;\n  }\n  if (start <= limit) ranges.push([start, limit]);\n  return ranges;\n}",
    "qa-flaky": "function solve(names, passed) {\n  const flags = new Map();\n  names.forEach((name, i) => {\n    const seen = flags.get(name) || [false, false];\n    seen[passed[i] ? 0 : 1] = true;\n    flags.set(name, seen);\n  });\n  return [...flags].filter(([, seen]) => seen[0] && seen[1]).map(([name]) => name);\n}",
}


def seed_practice(db, users, now):
    if now.tzinfo is None:
        raise ValueError("Demo dates must be timezone-aware")
    now = now.astimezone(timezone.utc)
    student = users["student"]
    uid = str(student["_id"])
    content = _resume_bytes()
    extracted = extract_document(RESUME_FILENAME, RESUME_MEDIA_TYPE, content)
    analysis = analyze_extracted_document(extracted)
    analysis.warnings.insert(0, DEMO_NOTE)
    resume = _put_example(db.resumes, {
        "_id": _object_id(now - timedelta(days=20), uid + ":resume"), "user_id": uid,
        "raw_text": extracted.text, "parsed_data": to_legacy_parsed_data(analysis),
        "summary": "Sample resume. " + build_resume_summary(analysis),
        "analysis": analysis.model_dump(mode="json"), "analysis_schema_version": analysis.schema_version,
        "parser_version": analysis.parser_version, "catalog_version": analysis.catalog_version,
        "demo_seed": DEMO_SEED, "demo_key": "student-resume", "demo_notice": DEMO_NOTE,
    }, {"user_id": uid, "demo_seed": DEMO_SEED, "demo_key": "student-resume"})
    db.users.update_one({"_id": student["_id"]}, {"$set": {"resume": {
        "summary": resume["summary"], "latest_resume_id": str(resume["_id"]),
        "analysis_schema_version": resume["analysis_schema_version"],
        "analysis_catalog_version": resume["catalog_version"]}}})

    candidate = users.get("candidate")
    if candidate and candidate["_id"] != student["_id"]:
        candidate_uid = str(candidate["_id"])
        candidate_document = extract_document("Aditi_Shah_Resume.docx", RESUME_MEDIA_TYPE,
            _resume_bytes(candidate["name"], candidate["email"]))
        candidate_analysis = analyze_extracted_document(candidate_document)
        candidate_analysis.warnings.insert(0, DEMO_NOTE)
        candidate_resume = _put_example(db.resumes, {
            "_id": _object_id(now - timedelta(days=18), candidate_uid + ":resume"), "user_id": candidate_uid,
            "raw_text": candidate_document.text,
            "parsed_data": to_legacy_parsed_data(candidate_analysis),
            "summary": "Sample resume. " + build_resume_summary(candidate_analysis),
            "analysis": candidate_analysis.model_dump(mode="json"), "analysis_schema_version": candidate_analysis.schema_version,
            "parser_version": candidate_analysis.parser_version, "catalog_version": candidate_analysis.catalog_version,
            "demo_seed": DEMO_SEED, "demo_key": "candidate-resume", "demo_notice": DEMO_NOTE,
        }, {"user_id": candidate_uid, "demo_seed": DEMO_SEED, "demo_key": "candidate-resume"})
        db.users.update_one({"_id": candidate["_id"]}, {"$set": {"resume": {
            "summary": candidate_resume["summary"], "latest_resume_id": str(candidate_resume["_id"]),
            "analysis_schema_version": candidate_resume["analysis_schema_version"],
            "analysis_catalog_version": candidate_resume["catalog_version"]}}})

    hr = [question for question in make_questions("HR", "hr", resume, "junior")
          if question["round"] in {"hr", "behavioral"}][:2]
    sql = make_questions("Backend", "technical", resume, "junior", focus_topic="sql")[:2]
    coding = make_questions("QA", "technical", resume, "junior", coding_practice=True, coding_only=True)
    strong = "In the Campus Library API project, I owned the request validation and database query. I chose a transaction because retries could create duplicate records. I added tests for repeated requests and empty input. The API then returned one consistent result, and I documented the trade-off for my teammates."
    weaker = "Our team worked on the API and I helped with the database. We reviewed the requests and wrote a short report about the project."
    records = [
        practice_session(student, now-timedelta(days=12), "hr-first", hr, persona="hr", domain="HR", answers=[weaker], score=54),
        practice_session(student, now-timedelta(days=8), "sql-first", sql, persona="technical", domain="Backend", answers=[weaker], score=58),
        practice_session(student, now-timedelta(days=5), "hr-improved", hr, persona="hr", domain="HR", answers=[strong], score=82),
        practice_session(student, now-timedelta(days=3), "sql-improved", sql, persona="technical", domain="Backend", answers=[strong], score=78),
        practice_session(student, now-timedelta(days=1), "coding-saved", coding, persona="technical", domain="QA"),
        practice_session(student, now-timedelta(minutes=20), "coding-active", coding, persona="technical", domain="QA", active=True),
    ]
    if users.get("candidate") and users["candidate"]["_id"] != student["_id"]:
        records.append(practice_session(users["candidate"], now-timedelta(days=2), "candidate-hr", hr,
                                       persona="hr", domain="HR", answers=[weaker], score=64))
    stored = []
    for record in records:
        stored.append(_put_example(db.interview_sessions, record,
            {"user_id": record["user_id"], "demo_seed": DEMO_SEED, "demo_key": record["demo_key"]}))

    from app.routes.preparation import PlanRequest, build_plan, storage_key
    from app.job_preparation import suggest_topics
    topics, uncovered = suggest_topics(JOB_DESCRIPTION)
    plan = build_plan(PlanRequest(target_role="Junior Backend Developer", domain="Backend",
        start_date=now.date(), interview_date=(now+timedelta(days=14)).date(), sessions_per_week=4,
        topic_ids=[topic["id"] for topic in topics]))
    plan["id"] = "demo-backend-preparation"
    task = plan["tasks"][0]
    check_key = f"plan:{plan['id']}:{task['id']}"
    bookmark_session = next(item for item in stored if item["demo_key"] == "sql-improved")
    reference = {"session_id": str(bookmark_session["_id"]), "question_id": bookmark_session["answers"][0]["question_id"]}
    db.users.update_one({"_id": student["_id"]}, {"$set": {"preparation": {
        "plan": plan, "checks": {storage_key(check_key): {"key": check_key, "completed": True}},
        "bookmarks": {storage_key(reference["session_id"]+":"+reference["question_id"]): reference},
        "reminder": {"enabled": False, "days": [0, 2, 4], "time": "18:30", "timezone": "Asia/Kolkata"},
    }}})

    assessments = [create_role_assessment(db, uid, "backend-developer"),
                   create_job_description_assessment(db, uid, JOB_DESCRIPTION)]
    for index, assessment in enumerate(assessments):
        explanation = assessment.score_explanation
        prefix = "Sample comparison; not a hiring probability. "
        db.resume_assessments.update_one({"assessment_id": assessment.assessment_id, "user_id": uid}, {"$set": {
            "demo_seed": DEMO_SEED, "demo_notice": DEMO_NOTE,
            "created_at": (now-timedelta(days=2-index)).isoformat(),
            "score_explanation": explanation if explanation.startswith(prefix) else prefix + explanation,
            "limitations": list(dict.fromkeys([DEMO_NOTE, *assessment.limitations])),
        }})

    coding_record = next(item for item in stored if item["demo_key"] == "coding-saved")
    db.question_flags.update_one({"session_id": str(coding_record["_id"]),
        "question_id": coding_record["answers"][0]["question_id"], "reason": "unclear-question"}, {"$setOnInsert": {
            "domain": "QA", "question": coding_record["questions"][0]["prompt"],
            "note": "The sample input description could make duplicate values clearer.", "status": "new",
            "updated_at": now.isoformat(), "demo_seed": DEMO_SEED}} , upsert=True)
    role_name = "Embedded Systems Engineer"
    db.role_requests.update_one({"_id": sha256((uid+":"+role_name.casefold()).encode()).hexdigest()}, {"$setOnInsert": {
        "user_id": uid, "role": role_name, "note": "Please add embedded systems practice focused on C, microcontrollers and debugging.",
        "status": "new", "created_at": now.isoformat(), "updated_at": now.isoformat(), "demo_seed": DEMO_SEED}}, upsert=True)
    return {"resume_id": str(resume["_id"]), "resume_filename": RESUME_FILENAME,
            "assessment_ids": [item.assessment_id for item in assessments],
            "sessions": {record["demo_key"]: str(record["_id"]) for record in stored},
            "completed_practice_sessions": sum(record["status"] == "completed" for record in stored),
            "active_practice_sessions": sum(record["status"] == "active" for record in stored),
            "preparation_tasks": len(plan["tasks"]), "suggested_topics": topics,
            "job_description": JOB_DESCRIPTION, "uncovered_skills": uncovered,
            "notice": DEMO_NOTE}
