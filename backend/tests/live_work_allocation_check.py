"""Real-Mongo posting, consented applications and competing owner awards.

Only a randomly named, ownership-marked loopback test database is used.
No provider, real email, charges or payouts are enabled.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit
from uuid import uuid4

from bson import ObjectId
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
URI = os.getenv("MONGODB_URL", "mongodb://127.0.0.1:27037/?replicaSet=interviewspar_demo")
assert urlsplit(URI).hostname in {"localhost", "127.0.0.1", "::1"}, "Use loopback MongoDB only."
RUN_ID = uuid4().hex
DATABASE = "interviewspar_demo_allocation_check_" + RUN_ID[:16]
os.environ.update(MONGODB_URL=URI, MONGODB_DATABASE=DATABASE,
                  JWT_SECRET="synthetic-allocation-check-" + RUN_ID,
                  MFA_ENCRYPTION_KEY=Fernet.generate_key().decode(), ADMIN_MFA_REQUIRED="false",
                  SMTP_HOST="", SMTP_FROM="", GROQ_API_KEY="", JUDGE0_API_URL="", JUDGE0_API_KEY="")

import main
from app.policies import PRIVACY_VERSION, TERMS_VERSION
from app.recruitment.core import key


def run(client, db):
    checks = []

    def check(label, condition):
        assert condition, label
        checks.append(label)
        print("PASS " + label, flush=True)

    def call(method, path, actor=None, body=None, status=200):
        main.requests.clear()
        response = client.request(method, "/api" + path, headers=actor["headers"] if actor else {},
                                  **({"json": body} if body is not None else {}))
        assert response.status_code == status, (path, response.status_code, response.text[:1200])
        return response.json()

    def account(name):
        result = call("POST", "/auth/signup", body={"name": name, "email": name + "@example.com",
                      "password": "AllocationCheck123", "accepted_terms": True,
                      "terms_version": TERMS_VERSION, "privacy_version": PRIVACY_VERSION}, status=201)
        row = db.users.find_one({"email": name + "@example.com"})
        db.users.update_one({"_id": row["_id"]}, {"$set": {"email_verified": True}})
        return {"id": str(row["_id"]), "name": name, "email": name + "@example.com",
                "headers": {"Authorization": "Bearer " + result["access_token"]}}

    owner, first, second, outsider = [account(name) for name in ("allocation-owner", "allocation-first", "allocation-second", "allocation-outsider")]
    organization = call("POST", "/recruitment/organizations", owner, {"name": "Synthetic allocation company", "kind": "company"}, 201)
    org_id = organization["_id"]
    db.recruitment_organizations.update_one({"_id": org_id}, {"$set": {"verification": "approved"}})
    rubric = [{"id": "api", "label": "API reasoning", "max_score": 5,
               "guidance": "Use an observed validation or failure-handling example to justify the score."}]
    opening = call("POST", f"/recruitment/organizations/{org_id}/openings", owner, {
        "title": "Backend developer", "domain": "Backend", "experience": "Entry level", "skills": ["Python", "SQL"],
        "description": "Build reliable Python APIs and reason about SQL queries using concrete examples.",
        "instructions": "Observe the candidate's reasoning; record evidence against every criterion.", "criteria": rubric}, 201)
    for actor in (first, second):
        db.recruitment_professionals.insert_one({"_id": actor["id"], "name": actor["id"][-6:], "email": actor["email"], "status": "approved",
            "headline": "Backend engineer and interviewer", "experience_years": 5, "expertise": ["Backend"],
            "professional_url": "https://example.com/fictional-profile", "verification_note": "Private operator evidence",
            "availability": [{"start": datetime.now(timezone.utc) + timedelta(days=1), "end": datetime.now(timezone.utc) + timedelta(days=2)}]})
    body = {"title": "Backend interview batch", "domain": "Backend", "expertise": ["Backend"],
            "min_experience_years": 2, "description": "Conduct structured backend interviews for three graduate candidates.",
            "planned_interviews": 3, "fee_per_interview_minor": 120000, "opening_id": opening["_id"]}
    posting = call("POST", f"/recruitment/organizations/{org_id}/interviewer-opportunities", owner, body, 201)
    board = call("GET", "/recruitment/interviewer-opportunities", first)["items"][0]
    check("Public work board shows company criteria, student count, INR rate and computed batch total",
          board["evaluation_criteria"] == rubric and board["planned_interviews"] == 3
          and board["fee_per_interview_minor"] == 120000 and board["total_fee_minor"] == 360000
          and board["currency"] == "INR" and "candidate_email" not in board)
    apply_path = "/recruitment/interviewer-opportunities/" + posting["_id"] + "/applications"
    application = {"note": "I can conduct backend interviews using evidence and the supplied evaluation brief.",
                   "conflict_clear": True, "share_consent": True, "accept_terms": True, "opportunity_version": posting["version"]}
    call("POST", apply_path, first, {**application, "accept_terms": False}, 422)
    call("POST", apply_path, first, {**application, "opportunity_version": 99}, 409)
    check("Applicants must explicitly accept current volume, rate and rubric", True)
    applications = [call("POST", apply_path, actor, application, 201) for actor in (first, second)]
    action_path = "/recruitment/interviewer-applications/" + applications[0]["_id"] + "/actions"
    call("POST", action_path, outsider, {"version": 0, "action": "accept"}, 404)
    db.recruitment_memberships.update_one({"_id": key(org_id, owner["id"])}, {"$set": {"role": "recruiter"}})
    call("POST", action_path, owner, {"version": 0, "action": "accept"}, 403)
    db.recruitment_memberships.update_one({"_id": key(org_id, owner["id"])}, {"$set": {"role": "owner"}})
    check("Only the actual company owner can award the posted compensation", True)

    def award(item):
        return client.post("/api/recruitment/interviewer-applications/" + item["_id"] + "/actions",
                           headers=owner["headers"], json={"version": 0, "action": "accept"})

    main.requests.clear()
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(award, applications))
    row = db.recruitment_interviewer_opportunities.find_one({"_id": posting["_id"]})
    check("Competing company accepts allocate the batch exactly once",
          sorted(response.status_code for response in responses) == [200, 409]
          and row["status"] == "allocated"
          and db.recruitment_interviewer_applications.count_documents({"opportunity_id": posting["_id"], "status": "accepted"}) == 1
          and db.recruitment_interviewer_applications.count_documents({"opportunity_id": posting["_id"], "status": "not_selected"}) == 1)
    winner = first if row["allocated_interviewer_id"] == first["id"] else second
    loser = second if winner is first else first
    own = call("GET", "/recruitment/work-allocations", winner)
    company = call("GET", f"/recruitment/work-allocations?org_id={org_id}&opening_id={opening['_id']}", owner)
    call("GET", f"/recruitment/work-allocations?org_id={org_id}", outsider, status=404)
    call("GET", f"/recruitment/work-allocations?org_id={org_id}", winner, status=404)
    check("Awarded work is visible only to the owner company and winning interviewer",
          own["total"] == company["total"] == 1 and call("GET", "/recruitment/work-allocations", loser)["total"] == 0
          and company["items"][0]["remaining_interviews"] == 3
          and "verification_note" not in company["items"][0]["interviewer_profile"])
    db.recruitment_openings.update_one({"_id": opening["_id"]}, {"$set": {"criteria.0.guidance": "A later draft must not alter awarded work."}})
    check("Awarded rate and evaluation brief stay immutable after role edits",
          call("GET", "/recruitment/work-allocations", winner)["items"][0]["allocation_snapshot"]["evaluation_criteria"] == rubric)
    call("POST", f"/recruitment/interviewer-opportunities/{posting['_id']}/status", owner, {"version": row["version"], "status": "open"}, 409)
    check("Awarded work cannot be reopened and silently allocated to another expert", True)

    single = call("POST", f"/recruitment/organizations/{org_id}/interviewer-opportunities", owner,
                  {**body, "title": "One-student interview batch", "planned_interviews": 1}, 201)
    applied = call("POST", f"/recruitment/interviewer-opportunities/{single['_id']}/applications", winner,
                   {**application, "opportunity_version": single["version"]}, 201)
    call("POST", f"/recruitment/interviewer-applications/{applied['_id']}/actions", owner,
         {"version": applied["version"], "action": "accept"})
    accepted_terms = db.recruitment_interviewer_opportunities.find_one({"_id": single["_id"]})["allocation_snapshot"]
    # Later role edits must not change the rubric used by the accepted batch.
    db.recruitment_openings.update_one({"_id": opening["_id"]}, {"$set": {"criteria.0.guidance": "A newer role draft after the award."}})
    candidate_a, candidate_b, operator = [account(name) for name in ("allocation-candidate-a", "allocation-candidate-b", "allocation-operator")]
    db.users.update_one({"_id": ObjectId(operator["id"])}, {"$set": {"recruitment_admin": True}})
    shared_start = datetime.now(timezone.utc) + timedelta(days=1, hours=1)
    shared_end = shared_start + timedelta(hours=8)

    def invited_booking(actor, hiring_role, company_owner, round_name="Technical round"):
        invite = call("POST", f"/recruitment/openings/{hiring_role['_id']}/candidates", company_owner,
                      {"candidates": [{"name": actor["name"], "email": actor["email"], "round_label": round_name}]}, 201)["invitations"][0]
        call("POST", f"/recruitment/invitations/{invite['id']}/accept", actor,
             {"consent": True, "availability": [{"start": shared_start.isoformat(), "end": shared_end.isoformat()}]})
        return db.recruitment_bookings.find_one({"candidate_user_id": actor["id"], "job_id": hiring_role["_id"], "round_label": round_name})

    bookings = [invited_booking(actor, opening, owner) for actor in (candidate_a, candidate_b)]
    assignment = {"allocation_id": single["_id"], "meeting_url": "https://example.com/fictional-interview",
                  "start": (shared_start + timedelta(hours=1)).isoformat(), "end": (shared_start + timedelta(hours=1, minutes=30)).isoformat()}
    first_path = "/recruitment/bookings/" + bookings[0]["_id"] + "/assignment"
    call("POST", first_path, owner, {**assignment, "version": bookings[0]["version"], "interviewer_id": loser["id"]}, 422)
    call("POST", first_path, owner, {key: value for key, value in {**assignment, "version": bookings[0]["version"]}.items() if key != "allocation_id"}, 422)
    check("Scheduling requires accepted work allocation and rejects arbitrary interviewer IDs", True)

    other_role = call("POST", f"/recruitment/organizations/{org_id}/openings", owner,
                      {**{field: opening[field] for field in ("domain", "experience", "skills", "description", "instructions", "criteria")}, "title": "Different backend role"}, 201)
    different_booking = invited_booking(candidate_a, other_role, owner)
    call("POST", f"/recruitment/bookings/{different_booking['_id']}/assignment", owner,
         {**assignment, "version": different_booking["version"]}, 404)
    foreign_company = call("POST", "/recruitment/organizations", outsider, {"name": "Other synthetic company", "kind": "company"}, 201)
    db.recruitment_organizations.update_one({"_id": foreign_company["_id"]}, {"$set": {"verification": "approved"}})
    foreign_role = call("POST", f"/recruitment/organizations/{foreign_company['_id']}/openings", outsider,
                       {**{field: opening[field] for field in ("domain", "experience", "skills", "description", "instructions", "criteria")}, "title": "Other company role"}, 201)
    foreign_booking = invited_booking(candidate_a, foreign_role, outsider)
    call("POST", f"/recruitment/bookings/{foreign_booking['_id']}/assignment", outsider,
         {**assignment, "version": foreign_booking["version"]}, 404)
    check("Accepted allocations cannot be reused for a different company or hiring role", True)

    def offer(item):
        index, booking = item
        start = shared_start + timedelta(hours=1 + index)
        return client.post("/api/recruitment/bookings/" + booking["_id"] + "/assignment", headers=owner["headers"],
                           json={**assignment, "version": booking["version"], "start": start.isoformat(), "end": (start + timedelta(minutes=30)).isoformat()})

    main.requests.clear()
    with ThreadPoolExecutor(max_workers=2) as pool:
        offers = list(pool.map(offer, enumerate(bookings)))
    check("Two non-overlapping candidate bookings cannot overfill one awarded interview",
          sorted(response.status_code for response in offers) == [200, 409]
          and db.recruitment_interviewer_opportunities.find_one({"_id": single["_id"]})["booked_interviews"] == 1)
    reserved_index = next(index for index, response in enumerate(offers) if response.status_code == 200)
    reserved = offers[reserved_index].json()
    check("The booked expert and evaluation rubric come from the accepted posting",
          reserved["interviewer_id"] == winner["id"] and reserved["job_snapshot"]["criteria"] == accepted_terms["evaluation_criteria"]
          and reserved["allocation_snapshot"]["fee_per_interview_minor"] == 120000)
    rescheduled = call("POST", "/recruitment/bookings/" + reserved["_id"] + "/assignment", owner,
                       {**assignment, "version": reserved["version"], "start": (shared_start + timedelta(hours=4)).isoformat(), "end": (shared_start + timedelta(hours=4, minutes=30)).isoformat()})
    check("Rescheduling the same allocation preserves one capacity reservation",
          db.recruitment_interviewer_opportunities.find_one({"_id": single["_id"]})["booked_interviews"] == 1)

    policy = call("POST", "/recruitment/pricing", operator, {
        "name": "Synthetic allocation test pricing", "currency": "INR", "currency_decimals": 2,
        "base_fee_minor": 99999, "company_fee_type": "fixed", "company_fee_value": 2000,
        "commission_type": "bps", "commission_value": 1000, "company_tax_bps": None,
        "company_tax_basis": "company_fee", "interviewer_tax_bps": None, "withholding_bps": None,
        "tax_notes": "Synthetic test policy, tax treatment requires separate review.", "mode": "test"}, 201)
    quoted = call("POST", f"/recruitment/bookings/{reserved['_id']}/quote", operator,
                  {"version": rescheduled["version"], "policy_id": policy["_id"]}, 201)
    saved_quote = db.recruitment_quotes.find_one({"_id": quoted["quote_id"]})
    check("The quote uses accepted compensation while preserving configured service fees and commission",
          saved_quote["base_fee_minor"] == 120000 and saved_quote["company_total_minor"] == 122000
          and saved_quote["interviewer_net_minor"] == 108000
          and db.recruitment_pricing.find_one({"_id": policy["_id"]})["base_fee_minor"] == 99999)

    college = call("POST", "/recruitment/organizations", outsider, {"name": "Synthetic consented college", "kind": "college"}, 201)
    db.recruitment_bookings.update_one({"_id": reserved["_id"]}, {"$set": {"college_id": college["_id"], "college_consent": True}})
    candidate = candidate_a if reserved_index == 0 else candidate_b
    candidate_view = call("GET", f"/recruitment/bookings/{reserved['_id']}", candidate)
    college_view = call("GET", f"/recruitment/bookings/{reserved['_id']}", outsider)
    check("Candidate and college never receive allocation rates or quotation details",
          all("allocation_snapshot" not in view and "fee_per_interview_minor" not in str(view) and "quote" not in view
              for view in (candidate_view, college_view)))
    call("POST", f"/recruitment/bookings/{reserved['_id']}/actions", candidate,
         {"version": quoted["version"], "action": "cancel", "note": "Synthetic candidate cancellation before attendance."})
    check("Cancellation before attendance releases the unused batch capacity",
          db.recruitment_interviewer_opportunities.find_one({"_id": single["_id"]})["booked_interviews"] == 0)
    unreserved = bookings[1 - reserved_index]
    retried = call("POST", f"/recruitment/bookings/{unreserved['_id']}/assignment", owner,
                   {**assignment, "version": unreserved["version"]})
    check("The previously blocked student can be booked after unused capacity is released",
          retried["status"] == "offered"
          and db.recruitment_interviewer_opportunities.find_one({"_id": single["_id"]})["booked_interviews"] == 1)
    print("Work allocation checks passed: " + str(len(checks)), flush=True)


if __name__ == "__main__":
    mongo = MongoClient(URI, serverSelectionTimeoutMS=5000)
    database = mongo[DATABASE]
    database.ci_run_owner.insert_one({"_id": "current", "run_id": RUN_ID})
    try:
        with TestClient(main.app) as client:
            run(client, database)
    finally:
        marker = database.ci_run_owner.find_one({"_id": "current"})
        if (DATABASE.startswith("interviewspar_demo_allocation_check_") and DATABASE.endswith(RUN_ID[:16])
                and marker and marker.get("run_id") == RUN_ID):
            mongo.drop_database(DATABASE)
            print("Disposable work-allocation database cleaned.", flush=True)
        mongo.close()
