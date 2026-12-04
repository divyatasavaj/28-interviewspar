"""Interviewer work stays company scoped, voluntary, verified and separate from bookings."""
from copy import deepcopy
from datetime import datetime, timezone
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/opportunity_unit")
os.environ.setdefault("JWT_SECRET", "test-only-opportunity-key-with-enough-entropy")

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from app.recruitment import opportunities as routes
from app.recruitment.core import key
from app.recruitment.interviews import approved_professional
from fastapi import HTTPException


class Cursor(list):
    def sort(self, fields):
        for field, direction in reversed(fields):
            super().sort(key=lambda row: row.get(field), reverse=direction < 0)
        return self

    def skip(self, amount):
        return Cursor(self[amount:])

    def limit(self, amount):
        return Cursor(self[:amount])


class Collection:
    def __init__(self):
        self.rows = []
        self.pipeline = None
        self.aggregate_rows = []

    def matches(self, row, query):
        for name, value in query.items():
            if isinstance(value, dict):
                if "$ne" in value and row.get(name) == value["$ne"]:
                    return False
                if "$in" in value and row.get(name) not in value["$in"]:
                    return False
            elif row.get(name) != value:
                return False
        return True

    def find(self, query, projection=None, **kwargs):
        return Cursor(deepcopy([row for row in self.rows if self.matches(row, query)]))

    def find_one(self, query, projection=None, **kwargs):
        return next(iter(self.find(query)), None)

    def insert_one(self, row, **kwargs):
        self.rows.append(deepcopy(row))
        return SimpleNamespace(inserted_id=row["_id"])

    def update_one(self, query, values, upsert=False, **kwargs):
        row = next((item for item in self.rows if self.matches(item, query)), None)
        if row is None:
            if not upsert:
                return SimpleNamespace(modified_count=0)
            row = deepcopy(query)
            self.rows.append(row)
        row.update(deepcopy(values.get("$set", {})))
        for name, value in values.get("$inc", {}).items():
            row[name] = row.get(name, 0) + value
        return SimpleNamespace(modified_count=1)

    def replace_one(self, query, row, upsert=False, **kwargs):
        existing = next((item for item in self.rows if self.matches(item, query)), None)
        if existing is not None:
            existing.clear()
            existing.update(deepcopy(row))
        elif upsert:
            self.rows.append(deepcopy(row))
        return SimpleNamespace(modified_count=int(existing is not None))

    def count_documents(self, query):
        return len(self.find(query))

    def aggregate(self, pipeline):
        self.pipeline = pipeline
        return deepcopy(self.aggregate_rows)


class Database:
    def __init__(self):
        self.collections = {}

    def __getitem__(self, name):
        return self.collections.setdefault(name, Collection())

    def __getattr__(self, name):
        return self[name]


class OpportunityTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.owner = {"_id": ObjectId(), "name": "Owner", "email": "owner@example.com", "email_verified": True}
        self.expert = {"_id": ObjectId(), "name": "Expert", "email": "expert@example.com", "email_verified": True}
        self.outsider = {"_id": ObjectId(), "name": "Other", "email": "other@example.com", "email_verified": True}
        self.user = self.owner
        self.company = {"_id": "company", "name": "Synthetic company", "kind": "company", "verification": "approved"}
        self.db.recruitment_organizations.rows.append(self.company)
        self.membership = {"_id": key("company", str(self.owner["_id"])), "user_id": str(self.owner["_id"]), "org_id": "company", "active": True, "role": "owner"}
        self.db.recruitment_memberships.rows.append(self.membership)
        self.profile = {"_id": str(self.expert["_id"]), "name": "Expert", "status": "approved", "experience_years": 6,
                        "headline": "Backend interviewer", "expertise": ["Backend"], "professional_url": "https://example.com/expert", "verification_note": "private"}
        self.db.recruitment_professionals.rows.append(self.profile)
        self.db.users.rows.extend([self.owner, self.expert, self.outsider])
        self.opening = {"_id": "main-opening", "org_id": "company", "title": "Backend graduate", "domain": "Backend", "status": "open",
                        "instructions": "Discuss trade-offs and support every score with observed evidence.",
                        "criteria": [{"id": "api", "label": "API reasoning", "max_score": 5, "guidance": "Explain validation and failure handling using one concrete example."}]}
        self.db.recruitment_openings.rows.append(self.opening)
        self.body = {"title": "Graduate backend interviewer", "domain": "Backend", "expertise": ["Backend"],
                     "min_experience_years": 5, "description": "Conduct structured backend interviews and submit evidence-based evaluations.", "planned_interviews": 12,
                     "opening_id": "main-opening", "fee_per_interview_minor": 50000}
        self.application = {"note": "I have conducted structured backend interviewing with concrete evaluation evidence.", "conflict_clear": True, "share_consent": True,
                            "accept_terms": True, "opportunity_version": 0}
        application = FastAPI()
        application.include_router(routes.router)
        application.dependency_overrides[routes.recruitment_db] = lambda: self.db
        application.dependency_overrides[routes.require_user] = lambda: self.user
        self.client = TestClient(application)
        transaction = patch.object(routes, "transact", side_effect=lambda db, fn: fn(None))
        audit = patch.object(routes, "audit")
        transaction.start()
        self.audit = audit.start()
        self.addCleanup(transaction.stop)
        self.addCleanup(audit.stop)

    def create(self, **extra):
        self.user = self.owner
        result = self.client.post("/recruitment/organizations/company/interviewer-opportunities", json={**self.body, **extra})
        self.assertEqual(result.status_code, 201, result.text)
        return result.json()

    def apply(self, opportunity):
        self.user = self.expert
        result = self.client.post(f'/recruitment/interviewer-opportunities/{opportunity["_id"]}/applications', json=self.application)
        self.assertEqual(result.status_code, 201, result.text)
        return result.json()

    def action(self, application, action, version=None):
        return self.client.post(f'/recruitment/interviewer-applications/{application["_id"]}/actions',
                                json={"version": application["version"] if version is None else version, "action": action})

    def test_company_post_apply_shortlist_and_withdraw_does_not_assign_any_candidate(self):
        opportunity = self.create()
        application = self.apply(opportunity)
        self.assertNotIn("verification_note", application["professional"])
        self.user = self.owner
        shortlisted = self.action(application, "shortlist")
        self.assertEqual(shortlisted.status_code, 200, shortlisted.text)
        self.assertEqual(routes.preferred_interviewer_ids(self.db, "company"), {str(self.expert["_id"])})
        self.assertEqual(routes.preferred_interviewer_ids(self.db, "other-company"), set())
        self.assertEqual(self.db.recruitment_bookings.rows, [], "Shortlisting is not a candidate assignment")
        applicants = self.client.get(f'/recruitment/interviewer-opportunities/{opportunity["_id"]}/applications').json()
        self.assertTrue(applicants["items"][0]["currently_eligible"])
        self.user = self.expert
        withdrawn = self.action(application, "withdraw", 1)
        self.assertEqual(withdrawn.status_code, 200, withdrawn.text)
        self.assertEqual(routes.preferred_interviewer_ids(self.db, "company"), set())

    def test_accept_allocates_complete_work_with_immutable_compensation_and_company_rubric(self):
        opportunity = self.create()
        self.assertEqual(opportunity["total_fee_minor"], 600000)
        self.assertEqual(opportunity["evaluation_criteria"], self.opening["criteria"])
        application = self.apply(opportunity)
        self.user = self.owner
        result = self.action(application, "accept")
        self.assertEqual(result.status_code, 200, result.text)
        posting = self.db.recruitment_interviewer_opportunities.rows[0]
        self.assertEqual(posting["status"], "allocated")
        self.assertEqual(posting["allocated_interviewer_id"], str(self.expert["_id"]))
        self.assertEqual(posting["booked_interviews"], 0)
        self.assertEqual(self.db.recruitment_bookings.rows, [])
        self.opening["criteria"][0]["guidance"] = "Changed later by the company"
        self.assertNotEqual(posting["allocation_snapshot"]["evaluation_criteria"], self.opening["criteria"])
        self.assertEqual(posting["allocation_snapshot"], self.db.recruitment_interviewer_applications.rows[0]["allocation_snapshot"])
        self.user = self.expert
        mine = self.client.get('/recruitment/interviewer-applications/mine').json()["items"][0]
        self.assertEqual(mine["status"], "accepted")
        self.assertEqual(mine["allocation_snapshot"]["fee_per_interview_minor"], 50000)
        self.assertEqual(self.action(mine, "withdraw").status_code, 409)

    def test_only_company_owner_can_award_and_other_applicants_cannot_take_allocated_work(self):
        opportunity = self.create()
        first = self.apply(opportunity)
        self.db.recruitment_professionals.rows.append({**deepcopy(self.profile), "_id": str(self.outsider["_id"]), "name": "Second expert"})
        self.user = self.outsider
        second = self.client.post(f'/recruitment/interviewer-opportunities/{opportunity["_id"]}/applications', json=self.application).json()
        self.user = self.owner
        self.membership["role"] = "recruiter"
        self.assertEqual(self.action(first, "accept").status_code, 403)
        self.membership["role"] = "owner"
        self.assertEqual(self.action(first, "accept").status_code, 200)
        self.assertEqual(self.action(first, "accept").status_code, 409)
        self.assertEqual(self.action(second, "accept", version=1).status_code, 409)
        self.assertEqual(self.db.recruitment_interviewer_applications.rows[1]["status"], "not_selected")
        posting = self.db.recruitment_interviewer_opportunities.rows[0]
        self.assertEqual(posting["allocated_application_id"], first["_id"])
        self.assertEqual(self.client.post(f'/recruitment/interviewer-opportunities/{opportunity["_id"]}/status', json={"version": posting["version"], "status": "open"}).status_code, 409)

    def test_application_must_acknowledge_current_terms_and_old_incomplete_posts_cannot_be_awarded(self):
        opportunity = self.create()
        self.user = self.expert
        path = f'/recruitment/interviewer-opportunities/{opportunity["_id"]}/applications'
        self.assertEqual(self.client.post(path, json={**self.application, "accept_terms": False}).status_code, 422)
        self.assertEqual(self.client.post(path, json={**self.application, "opportunity_version": 3}).status_code, 409)
        application = self.apply(opportunity)
        self.user = self.owner
        posting = self.db.recruitment_interviewer_opportunities.rows[0]
        posting.pop("fee_per_interview_minor")
        self.assertFalse(routes.opportunity_view(posting)["terms_complete"])
        self.assertEqual(self.action(application, "accept").status_code, 409)
        self.assertEqual(posting["status"], "open")

    def test_work_allocations_are_company_and_awarded_expert_scoped_without_candidate_data(self):
        opportunity = self.create()
        application = self.apply(opportunity)
        self.user = self.owner
        self.assertEqual(self.action(application, "accept").status_code, 200)
        self.profile["availability"] = [{"start": "2030-01-01T09:00:00Z", "end": "2030-01-01T10:00:00Z"}]
        self.db.recruitment_interviewer_opportunities.rows[0]["candidate_email"] = "private@example.com"
        company = self.client.get('/recruitment/work-allocations?org_id=company&opening_id=main-opening').json()
        self.assertEqual(company["items"][0]["interviewer_profile"]["availability"], self.profile["availability"])
        self.assertEqual(company["items"][0]["remaining_interviews"], 12)
        self.assertNotIn("candidate_email", company["items"][0])
        self.assertNotIn("verification_note", company["items"][0]["interviewer_profile"])
        self.user = self.expert
        self.assertEqual(self.client.get('/recruitment/work-allocations').json()["total"], 1)
        self.assertEqual(self.client.get('/recruitment/work-allocations?org_id=company').status_code, 404)
        self.user = self.outsider
        self.assertEqual(self.client.get('/recruitment/work-allocations').json()["total"], 0)

    def test_company_must_be_approved_and_actor_must_be_authorized_to_publish(self):
        for state in ["unverified", "pending", "suspended", "rejected"]:
            self.company["verification"] = state
            self.assertIn(self.client.post('/recruitment/organizations/company/interviewer-opportunities', json=self.body).status_code, [403, 404])
        self.company["verification"] = "approved"
        self.membership["role"] = "viewer"
        self.assertEqual(self.client.post('/recruitment/organizations/company/interviewer-opportunities', json=self.body).status_code, 404)
        self.assertEqual(self.client.get('/recruitment/organizations/company/interviewer-opportunities').status_code, 200)
        self.membership["role"] = "owner"
        self.owner["email_verified"] = False
        self.assertEqual(self.client.post('/recruitment/organizations/company/interviewer-opportunities', json=self.body).status_code, 403)
        self.assertFalse(self.db.recruitment_interviewer_opportunities.rows)

    def test_linked_opening_must_belong_to_the_company_and_match_domain_and_be_open(self):
        opening = {**deepcopy(self.opening), "_id": "opening", "org_id": "foreign"}
        self.db.recruitment_openings.rows.append(opening)
        path = '/recruitment/organizations/company/interviewer-opportunities'
        self.assertEqual(self.client.post(path, json={**self.body, "opening_id": "opening"}).status_code, 404)
        opening["org_id"] = "company"
        opening["status"] = "closed"
        self.assertEqual(self.client.post(path, json={**self.body, "opening_id": "opening"}).status_code, 409)
        opening["status"] = "open"
        opening["domain"] = "Frontend"
        self.assertEqual(self.client.post(path, json={**self.body, "opening_id": "opening"}).status_code, 422)
        opening["domain"] = "Backend"
        self.assertEqual(self.create(opening_id="opening")["opening_title"], "Backend graduate")

    def test_closed_or_suspended_company_and_unverified_expert_cannot_receive_applications(self):
        opportunity = self.create()
        row = self.db.recruitment_interviewer_opportunities.rows[0]
        self.user = self.expert
        path = f'/recruitment/interviewer-opportunities/{opportunity["_id"]}/applications'
        row["status"] = "closed"
        self.assertEqual(self.client.post(path, json=self.application).status_code, 409)
        row["status"] = "open"
        self.company["verification"] = "suspended"
        self.assertEqual(self.client.post(path, json=self.application).status_code, 409)
        self.company["verification"] = "approved"
        self.profile["status"] = "pending"
        self.assertEqual(self.client.post(path, json=self.application).status_code, 403)
        self.profile["status"] = "approved"
        self.expert["email_verified"] = False
        self.assertEqual(self.client.post(path, json=self.application).status_code, 403)
        self.assertFalse(self.db.recruitment_interviewer_applications.rows)

    def test_expertise_experience_and_independence_are_checked_at_application(self):
        opportunity = self.create()
        self.user = self.expert
        path = f'/recruitment/interviewer-opportunities/{opportunity["_id"]}/applications'
        self.profile["expertise"] = ["Frontend"]
        self.assertEqual(self.client.post(path, json=self.application).status_code, 422)
        self.profile["expertise"] = ["Backend"]
        self.profile["experience_years"] = 2
        self.assertEqual(self.client.post(path, json=self.application).status_code, 422)
        self.profile["experience_years"] = 6
        self.db.recruitment_memberships.rows.append({"_id": key("company", str(self.expert["_id"])), "active": True, "role": "viewer"})
        self.assertEqual(self.client.post(path, json=self.application).status_code, 409)

    def test_duplicate_and_stale_reapplication_are_refused_and_withdrawn_can_reapply(self):
        opportunity = self.create()
        application = self.apply(opportunity)
        path = f'/recruitment/interviewer-opportunities/{opportunity["_id"]}/applications'
        self.assertEqual(self.client.post(path, json=self.application).status_code, 409)
        self.assertEqual(self.action(application, "withdraw", 7).status_code, 409)
        self.assertEqual(self.action(application, "withdraw").status_code, 200)
        self.assertEqual(self.client.post(path, json=self.application).status_code, 409)
        result = self.client.post(path, json={**self.application, "version": 1})
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(result.json()["version"], 2)
        self.assertEqual(len(self.db.recruitment_interviewer_applications.rows), 1)

    def test_only_own_company_sees_applications_and_only_applicant_can_withdraw(self):
        opportunity = self.create()
        application = self.apply(opportunity)
        self.user = self.outsider
        self.assertEqual(self.client.get(f'/recruitment/interviewer-opportunities/{opportunity["_id"]}/applications').status_code, 404)
        self.assertEqual(self.action(application, "shortlist").status_code, 404)
        self.assertEqual(self.action(application, "withdraw").status_code, 404)
        self.assertEqual(self.client.get('/recruitment/interviewer-applications/mine').json()["items"], [])
        self.user = self.expert
        self.assertEqual(len(self.client.get('/recruitment/interviewer-applications/mine').json()["items"]), 1)
        self.assertEqual(self.action(application, "shortlist").status_code, 404)

    def test_shortlist_rechecks_current_professional_status_email_and_company_independence(self):
        opportunity = self.create()
        application = self.apply(opportunity)
        self.user = self.owner
        self.profile["status"] = "suspended"
        self.assertEqual(self.action(application, "shortlist").status_code, 409)
        self.profile["status"] = "approved"
        self.expert["email_verified"] = False
        self.assertEqual(self.action(application, "shortlist").status_code, 409)
        self.expert["email_verified"] = True
        self.profile["expertise"] = ["Frontend"]
        self.assertEqual(self.action(application, "shortlist").status_code, 409)
        self.profile["expertise"] = ["Backend"]
        self.db.recruitment_memberships.rows.append({"_id": key("company", str(self.expert["_id"])), "active": True})
        self.assertEqual(self.action(application, "shortlist").status_code, 409)

    def test_opportunity_status_uses_versions_and_does_not_change_existing_bookings(self):
        opportunity = self.create()
        self.db.recruitment_bookings.rows.append({"_id": "existing", "status": "scheduled"})
        path = f'/recruitment/interviewer-opportunities/{opportunity["_id"]}/status'
        self.assertEqual(self.client.post(path, json={"version": 3, "status": "closed"}).status_code, 409)
        self.assertEqual(self.client.post(path, json={"version": 0, "status": "closed"}).status_code, 200)
        self.assertEqual(self.db.recruitment_bookings.rows, [{"_id": "existing", "status": "scheduled"}])
        self.create()
        self.assertEqual(self.client.post(path, json={"version": 1, "status": "open"}).status_code, 409)

    def test_applicant_cannot_use_administrator_privilege_to_review_their_own_application(self):
        opportunity = self.create()
        application = self.apply(opportunity)
        self.expert["recruitment_admin"] = True
        self.assertEqual(self.action(application, "shortlist").status_code, 403)
        self.assertEqual(self.action(application, "decline").status_code, 403)
        self.assertEqual(self.action(application, "withdraw").status_code, 200)

    def test_booking_eligibility_rechecks_current_account_in_addition_to_professional_approval(self):
        expert_id = str(self.expert["_id"])
        self.assertEqual(approved_professional(self.db, expert_id, None)["_id"], expert_id)
        for state in (False, "true", None):
            self.expert["email_verified"] = state
            with self.assertRaises(HTTPException) as error:
                approved_professional(self.db, expert_id, None)
            self.assertEqual(error.exception.status_code, 409)
        self.db.users.rows.remove(self.expert)
        with self.assertRaises(HTTPException) as error:
            approved_professional(self.db, expert_id, None)
        self.assertEqual(error.exception.status_code, 409)
        self.profile["_id"] = "legacy-non-account"
        with self.assertRaises(HTTPException) as error:
            approved_professional(self.db, "legacy-non-account", None)
        self.assertEqual(error.exception.status_code, 409)

    def test_board_filters_approved_companies_before_paging_and_hides_private_fields(self):
        opportunity = self.create()
        self.user = self.expert
        row = {**self.db.recruitment_interviewer_opportunities.rows[0], "candidate_email": "private@example.com", "company_fee_minor": 123,
               "company": {**self.company, "gstin": "private-tax"}}
        self.db.recruitment_interviewer_opportunities.aggregate_rows = [{"items": [row], "count": [{"total": 53}]}]
        response = self.client.get('/recruitment/interviewer-opportunities?q=(api).*&offset=20&limit=20')
        self.assertEqual(response.status_code, 200, response.text)
        output = response.json()
        self.assertTrue(output["has_more"])
        self.assertTrue(output["items"][0]["matches_requirements"])
        self.assertNotIn("private", str(output))
        pipeline = self.db.recruitment_interviewer_opportunities.pipeline
        self.assertIn({"$match": {"company.kind": "company", "company.verification": "approved"}}, pipeline)
        self.assertIn({"$match": {"own_membership": {"$eq": []}}}, pipeline)
        self.assertEqual(pipeline[-1]["$facet"]["items"][-2:], [{"$skip": 20}, {"$limit": 20}])
        self.assertEqual(pipeline[-2]["$match"]["$or"][0]["title"]["$regex"], r"\(api\)\.\*")

    def test_validation_rejects_payments_candidate_fields_missing_consent_and_bad_paging(self):
        for body in [{**self.body, "planned_interviews": 0}, {**self.body, "min_experience_years": "5"},
                     {**self.body, "candidate_email": "private@example.com"}, {**self.body, "platform_fee": 1}]:
            with self.assertRaises(ValidationError):
                routes.Opportunity(**body)
        for field in ("share_consent", "conflict_clear", "accept_terms"):
            for value in (False, 1, "true", None):
                with self.assertRaises(ValidationError):
                    routes.Application(**{**self.application, field: value})
        for query in ['limit=0', 'limit=101', 'offset=-1', 'q=' + 'x' * 121]:
            self.assertEqual(self.client.get('/recruitment/interviewer-opportunities?' + query).status_code, 422)


if __name__ == '__main__':
    unittest.main()
