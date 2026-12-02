"""Bilateral consent, organization isolation and revocation for interview partners."""
import os
os.environ.setdefault("MONGODB_URL", "mongodb://127.0.0.1:27017/partnership_unit")
os.environ.setdefault("JWT_SECRET", "synthetic-partnership-unit-test-secret")

from copy import deepcopy
from types import SimpleNamespace
import re
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from app.recruitment.core import key
from app.recruitment import partnerships as p


def matches(row, query):
    for field, expected in query.items():
        value = row.get(field)
        if isinstance(expected, dict):
            if "$in" in expected and value not in expected["$in"]:
                return False
            if "$regex" in expected and not re.search(expected["$regex"], str(value or ""), re.I):
                return False
        elif isinstance(value, list):
            if expected not in value:
                return False
        elif value != expected:
            return False
    return True


class Cursor(list):
    def sort(self, fields):
        for field, direction in reversed(fields):
            super().sort(key=lambda row: row.get(field, ""), reverse=direction < 0)
        return self

    def skip(self, offset):
        return Cursor(self[offset:])

    def limit(self, limit):
        return Cursor(self[:limit])


class Collection:
    def __init__(self):
        self.rows = {}

    def find(self, query, *args, **kwargs):
        return Cursor(deepcopy(row) for row in self.rows.values() if matches(row, query))

    def find_one(self, query, *args, **kwargs):
        return next(iter(self.find(query)), None)

    def count_documents(self, query):
        return len(self.find(query))

    def replace_one(self, query, row, **kwargs):
        self.rows[row["_id"]] = deepcopy(row)

    def update_one(self, query, changes, **kwargs):
        row = next((item for item in self.rows.values() if matches(item, query)), None)
        if row is None and kwargs.get("upsert"):
            row = deepcopy(query)
            self.rows[row["_id"]] = row
        if row is None:
            return SimpleNamespace(modified_count=0)
        row.update(deepcopy(changes.get("$set", {})))
        for field, amount in changes.get("$inc", {}).items():
            row[field] = row.get(field, 0) + amount
        for field, value in changes.get("$push", {}).items():
            row.setdefault(field, []).append(deepcopy(value))
        for field, value in changes.get("$addToSet", {}).items():
            if value not in row.setdefault(field, []):
                row[field].append(value)
        for field, value in changes.get("$pull", {}).items():
            row[field] = [item for item in row.get(field, []) if item != value]
        return SimpleNamespace(modified_count=1)

    def update_many(self, query, changes, **kwargs):
        for row in self.find(query):
            self.update_one({"_id": row["_id"]}, changes, **kwargs)


class Database:
    def __init__(self):
        self.collections = {}

    def __getitem__(self, name):
        return self.collections.setdefault(name, Collection())

    def __getattr__(self, name):
        return self[name]


class PartnershipTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.company = {"_id": "company", "name": "Company", "kind": "company", "verification": "approved",
                        "website": "https://example.com", "gstin": "private-tax", "address": "private-address"}
        self.college = {"_id": "college", "name": "College", "kind": "college", "verification": "approved"}
        self.db.recruitment_organizations.rows = {row["_id"]: row for row in (self.company, self.college)}
        self.owner = {"_id": "owner", "email_verified": True}
        self.coordinator = {"_id": "coordinator", "email_verified": True}
        self.platform_admin = {"_id": "platform-admin", "email_verified": True, "recruitment_admin": True}
        for org, person in (("company", "owner"), ("college", "coordinator")):
            self.member(org, person)
        self.db.recruitment_openings.rows["job"] = {"_id": "job", "org_id": "company", "title": "API engineer",
                                                     "status": "open", "partner_college_ids": [], "version": 0,
                                                     "created_at": p.now(), "private_company_note": "private"}
        self.transaction = patch.object(p, "transact", side_effect=lambda db, action: action("transaction"))
        self.transaction.start()
        self.addCleanup(self.transaction.stop)
        self.events = patch.object(p, "audit").start()
        self.addCleanup(patch.stopall)

    def member(self, org, person, role="owner"):
        identifier = key(org, person)
        self.db.recruitment_memberships.rows[identifier] = {"_id": identifier, "org_id": org, "user_id": person,
                                                            "active": True, "role": role}

    def request(self, org="company", user=None):
        return p.request_partnership(org, p.PartnershipRequest(partner_org_id="college" if org == "company" else "company",
                                                              message="Please connect our teams for interviews."),
                                     db=self.db, user=user or (self.owner if org == "company" else self.coordinator))

    def action(self, row, action="accept", org="college", user=None, version=None):
        return p.decide_partnership(row["_id"], p.PartnershipAction(org_id=org, action=action,
            version=row["version"] if version is None else version, message="Reviewed this organization request."),
            db=self.db, user=user or (self.owner if org == "company" else self.coordinator))

    def connect(self):
        return self.action(self.request())

    def collaborate(self, org="company", user=None):
        return p.request_collaboration(org, p.CollaborationRequest(partner_org_id="college" if org == "company" else "company",
            opening_id="job", message="Please conduct interviews for this hiring opening."), db=self.db,
            user=user or (self.owner if org == "company" else self.coordinator))

    def decide_collaboration(self, row, action="accept", org="college", user=None):
        return p.decide_collaboration(row["_id"], p.PartnershipAction(org_id=org, action=action, version=row["version"],
            message="Reviewed the specific interview collaboration."), db=self.db,
            user=user or (self.owner if org == "company" else self.coordinator))

    def test_request_needs_actual_verified_writer_and_both_platform_approvals(self):
        self.member("company", "viewer", "viewer")
        for user in ({"_id": "viewer", "email_verified": True}, {"_id": "owner", "email_verified": False}, self.platform_admin):
            with self.subTest(user=user), self.assertRaises(HTTPException):
                self.request(user=user)
        self.college["verification"] = "pending"
        with self.assertRaises(HTTPException) as error:
            self.request()
        self.assertEqual(error.exception.status_code, 409)
        self.assertFalse(self.db.recruitment_partnerships.rows)

    def test_either_party_can_request_but_only_independent_counterparty_can_accept(self):
        requested = self.request()
        self.assertEqual(requested["status"], "pending")
        self.assertFalse(requested["can_respond"])
        with self.assertRaises(HTTPException) as error:
            self.action(requested, org="company")
        self.assertEqual(error.exception.status_code, 403)
        self.member("college", "owner")
        with self.assertRaises(HTTPException):
            self.action(requested, user=self.owner)
        with self.assertRaises(HTTPException):
            self.action(requested, user=self.platform_admin)
        active = self.action(requested)
        self.assertEqual(active["status"], "active")
        self.action(active, "end", org="company")
        from_college = self.request("college")
        self.assertEqual(self.action(from_college, org="company")["status"], "active")

    def test_duplicate_pending_or_active_requests_and_stale_responses_are_rejected(self):
        requested = self.request()
        with self.assertRaises(HTTPException):
            self.request("college")
        active = self.action(requested)
        with self.assertRaises(HTTPException):
            self.request()
        with self.assertRaises(HTTPException) as stale:
            self.action(active, "end", org="company", version=0)
        self.assertEqual(stale.exception.status_code, 409)
        self.assertEqual(self.db.recruitment_partnerships.rows[active["_id"]]["status"], "active")

    def test_unrelated_org_same_kind_or_self_cannot_create_or_decide_relationship(self):
        for other in ("company", "other-company"):
            self.db.recruitment_organizations.rows["other-company"] = {**self.company, "_id": "other-company"}
            with self.assertRaises(HTTPException):
                p.request_partnership("company", p.PartnershipRequest(partner_org_id=other, message="Connect our interview teams."),
                                      db=self.db, user=self.owner)
        requested = self.request()
        with self.assertRaises(HTTPException) as error:
            self.action(requested, org="other-company", user=self.platform_admin)
        self.assertEqual(error.exception.status_code, 404)

    def test_opening_requests_need_active_partnership_and_acceptance_before_referral(self):
        with self.assertRaises(HTTPException):
            self.collaborate()
        self.connect()
        requested = self.collaborate()
        job = self.db.recruitment_openings.rows["job"]
        self.assertEqual(job["partner_college_ids"], [])
        with self.assertRaises(HTTPException):
            p.require_collaboration(self.db, job, "college")
        self.decide_collaboration(requested)
        self.assertEqual(job["partner_college_ids"], ["college"])
        self.assertEqual(p.require_collaboration(self.db, job, "college")["status"], "active")
        self.company["verification"] = "suspended"
        with self.assertRaises(HTTPException):
            p.require_collaboration(self.db, job, "college")

    def test_suspended_party_and_closed_or_foreign_opening_cannot_be_accepted(self):
        self.connect()
        requested = self.collaborate("college")
        self.db.recruitment_openings.rows["job"]["status"] = "closed"
        with self.assertRaises(HTTPException):
            self.decide_collaboration(requested, org="company")
        self.assertEqual(self.db.recruitment_collaborations.rows[requested["_id"]]["status"], "pending")
        self.db.recruitment_openings.rows["job"].update(status="open", org_id="other-company")
        with self.assertRaises(HTTPException):
            self.collaborate()

    def test_admin_can_end_but_cannot_manufacture_partner_consent_and_existing_interviews_remain(self):
        active = self.connect()
        requested = self.collaborate()
        self.decide_collaboration(requested)
        self.db.recruitment_bookings.rows["existing"] = {"_id": "existing", "status": "scheduled", "candidate_user_id": "student"}
        original_booking = deepcopy(self.db.recruitment_bookings.rows)
        ended = self.action(active, "end", user=self.platform_admin)
        self.assertEqual(ended["status"], "ended")
        self.assertEqual(self.db.recruitment_openings.rows["job"]["partner_college_ids"], [])
        self.assertEqual(self.db.recruitment_collaborations.rows[requested["_id"]]["status"], "ended")
        self.assertEqual(self.db.recruitment_bookings.rows, original_booking)
        with self.assertRaises(HTTPException):
            p.require_collaboration(self.db, self.db.recruitment_openings.rows["job"], "college")

    def test_directory_discloses_only_approved_public_fields_and_connection_state(self):
        self.db.recruitment_organizations.rows["unverified"] = {**self.college, "_id": "unverified", "verification": "unverified"}
        requested = self.request()
        result = p.directory(org_id="company", q="College", offset=0, limit=25, db=self.db, user=self.owner)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["partnership_status"], "pending")
        self.assertEqual(result["items"][0]["direction"], "outgoing")
        self.assertNotIn("gstin", str(result))
        self.assertNotIn("private", str(result))
        self.action(requested)
        opportunities = p.opportunities("college", offset=0, limit=25, db=self.db, user=self.coordinator)
        self.assertEqual(opportunities["items"][0]["title"], "API engineer")
        self.assertNotIn("private_company_note", str(opportunities))

    def test_viewers_and_admin_oversight_get_no_accept_controls(self):
        self.request()
        self.member("college", "viewer", "viewer")
        result = p.partnerships("college", offset=0, limit=25, db=self.db, user={"_id": "viewer", "email_verified": True})
        self.assertFalse(result["items"][0]["can_respond"])
        self.assertFalse(result["items"][0]["can_end"])
        oversight = p.partnership_oversight(offset=0, limit=25, db=self.db, user=self.platform_admin)
        self.assertFalse(oversight["items"][0]["can_respond"])
        self.assertTrue(oversight["items"][0]["can_end"])
        with self.assertRaises(HTTPException):
            p.partnership_oversight(offset=0, limit=25, db=self.db, user=self.owner)

    def test_inputs_bound_messages_and_disallow_privilege_or_status_injection(self):
        for values in ({"message": "short"}, {"message": "x" * 2001}, {"status": "active"}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                p.PartnershipRequest(**{"partner_org_id": "college", "message": "Please connect our teams.", **values})
        with self.assertRaises(ValidationError):
            p.PartnershipAction(org_id="college", version=True, action="accept", message="Reviewed request")


if __name__ == "__main__":
    unittest.main()
