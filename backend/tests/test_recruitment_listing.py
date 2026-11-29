"""Search scope, server paging, and reusable-template boundaries."""
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/recruitment_listing_unit")
os.environ.setdefault("JWT_SECRET", "test-only-recruitment-listing-key-with-enough-entropy")

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.recruitment.listing import booking_page, booking_query
from app.routes import recruitment as routes
from app.routes import recruitment_templates as templates


def opening():
    return {"title": "Backend engineer", "domain": "Backend", "experience": "Entry level",
            "skills": ["APIs"], "description": "Design useful APIs and explain reliable data storage.",
            "criteria": [{"id": "api", "label": "API reasoning", "max_score": 5,
                          "guidance": "Support design choices with a concrete API example."}]}


class RecruitmentListingTests(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.user = {"_id": "candidate", "email": "candidate@example.com", "name": "Candidate", "email_verified": True}
        app = FastAPI()
        app.include_router(routes.router)
        app.include_router(templates.router)
        app.dependency_overrides[routes.recruitment_db] = lambda: self.db
        app.dependency_overrides[routes.require_user] = lambda: self.user
        self.client = TestClient(app)

    def test_literal_search_cannot_replace_tenant_or_participant_scope(self):
        scope = {"org_id": "company-one"}
        query = booking_query(scope, "scheduled", "  (a+).*  ")
        self.assertEqual(query["$and"][0], scope)
        self.assertEqual(query["$and"][1], {"status": "scheduled"})
        searches = query["$and"][2]["$or"]
        self.assertTrue(all(next(iter(row.values()))["$regex"] == r"\(a\+\)\.\*" for row in searches))
        self.assertFalse(any("candidate_email" in row for row in searches), "Expert searches must not reveal a hidden candidate email")
        self.assertEqual(booking_query(scope), scope)

    def test_own_bookings_filter_before_pagination_and_ignore_other_user_ids(self):
        with patch.object(routes, "booking_page", return_value={"items": [], "has_more": False}) as paged:
            response = self.client.get("/recruitment/my-bookings?role=interviewer&status=reviewed&q=Old&offset=125&limit=25")
            self.assertEqual(response.status_code, 200)
            args = paged.call_args.args
            self.assertEqual(args[1]["$and"][0], {"interviewer_id": "candidate"})
            self.assertEqual(args[1]["$and"][1], {"status": "reviewed"})
            self.assertEqual(args[3:], (125, 25, "upcoming"))
        for query in ["role=administrator", "limit=0", "limit=101", "offset=-1", "status=unknown", "sort=invalid", "q=" + "x" * 121]:
            with self.subTest(query=query):
                self.assertEqual(self.client.get("/recruitment/my-bookings?" + query).status_code, 422)

    def test_company_search_keeps_organization_authorization(self):
        with patch.object(routes, "org_access", side_effect=HTTPException(404, "Not found")), patch.object(routes, "booking_page") as paged:
            self.assertEqual(self.client.get("/recruitment/organizations/other/bookings?q=Person").status_code, 404)
            paged.assert_not_called()
        with patch.object(routes, "org_access"), patch.object(routes, "booking_page", return_value={"items": []}) as paged:
            self.assertEqual(self.client.get("/recruitment/organizations/company-one/bookings?status=scheduled&offset=100").status_code, 200)
            self.assertEqual(paged.call_args.args[1]["$and"][0], {"org_id": "company-one"})

    def test_workspace_limits_preview_without_losing_older_active_interview_routing(self):
        self.db.recruitment_bookings.find_one.side_effect = [{"_id": "older-active"}, None]
        self.db.recruitment_professionals.find_one.return_value = None
        with patch.object(routes, "page", return_value=[]) as page:
            result = routes.workspace(db=self.db, user=self.user)
        self.assertTrue(result["has_active_candidate_bookings"])
        self.assertFalse(result["has_interviewer_bookings"])
        self.assertEqual(result["bookings_preview_limit"], 10)
        self.assertEqual(page.call_args.kwargs["limit"], 10)

    def test_page_metadata_does_not_stop_at_one_hundred_and_candidates_get_only_released_feedback(self):
        self.db.recruitment_bookings.count_documents.return_value = 237
        self.db.recruitment_bookings.aggregate.return_value = [{
            "_id": "old-booking", "org_id": "company", "candidate_user_id": "candidate",
            "candidate_email": "candidate@example.com", "status": "reviewed", "created_at": datetime.now(timezone.utc),
            "evaluation": {"revision": 2, "internal_notes": "private"},
            "released_evaluation": {"revision": 1}, "released_decision": "pending",
        }]
        result = booking_page(self.db, {"candidate_user_id": "candidate"}, self.user, 125, 25)
        self.assertEqual((result["total"], result["offset"], result["has_more"]), (237, 125, True))
        self.assertEqual(result["items"][0]["evaluation"], {"revision": 1})
        pipeline = self.db.recruitment_bookings.aggregate.call_args.args[0]
        self.assertEqual(pipeline[0], {"$match": {"candidate_user_id": "candidate"}})
        self.assertLess(next(i for i, item in enumerate(pipeline) if "$sort" in item), next(i for i, item in enumerate(pipeline) if "$skip" in item))
        self.assertIn({"$skip": 125}, pipeline)
        self.assertIn({"$limit": 25}, pipeline)

    def test_templates_cannot_capture_candidate_data_or_partner_permissions(self):
        data = {"name": "Backend starter", "opening": opening()}
        self.assertEqual(templates.Template(**data).opening.skills, ["APIs"])
        for extra in [{"candidate_email": "private@example.com"}, {"partner_college_ids": ["college"]}]:
            with self.subTest(extra=extra), self.assertRaises(ValidationError):
                templates.Template(**{**data, "opening": {**opening(), **extra}})

    def test_template_write_requires_staff_and_cannot_delete_another_company_template(self):
        with patch.object(templates, "transact", side_effect=lambda db, fn: fn(None)), patch.object(templates, "org_access", side_effect=HTTPException(404, "Not found")):
            self.assertEqual(self.client.post("/recruitment/organizations/company/templates", json={"name": "Starter", "opening": opening()}).status_code, 404)
            self.db.recruitment_templates.insert_one.assert_not_called()
        with patch.object(templates, "transact", side_effect=lambda db, fn: fn(None)), patch.object(templates, "org_access"), patch.object(templates, "get_record", return_value={"org_id": "other"}):
            self.assertEqual(self.client.delete("/recruitment/organizations/company/templates/private").status_code, 404)
            self.db.recruitment_templates.delete_one.assert_not_called()


if __name__ == "__main__":
    unittest.main()
