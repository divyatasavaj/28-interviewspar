"""Bilateral company/college connections and opening-specific interview requests.

Platform verification, partnership consent and a college's participation in an
opening are separate decisions. None of these decisions shares private student
practice or bypasses the existing per-candidate consent and invitation checks.
"""
import re
from datetime import timedelta
from typing import Literal

from bson.codec_options import CodecOptions
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field

from app.database import get_db
from app.recruitment.core import (
    admin, audit, gate_resources, get_record, key, now, org_access, require_admin, transact,
    user_id, verified,
)
from app.recruitment.schemas import Input
from app.routes.auth import require_user
from app.recruitment.workflow_updates import DEFAULTS, timing, workflow_policy

router = APIRouter(prefix="/recruitment", tags=["recruitment partnerships"])


def partnership_db(db=Depends(get_db)):
    return db.with_options(codec_options=CodecOptions(tz_aware=True))


class PartnershipRequest(Input):
    partner_org_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=10, max_length=2000)


class CollaborationRequest(PartnershipRequest):
    opening_id: str = Field(min_length=1, max_length=128)


class PartnershipAction(Input):
    org_id: str = Field(min_length=1, max_length=128)
    version: int = Field(strict=True, ge=0)
    action: Literal["accept", "decline", "end"]
    message: str = Field(min_length=5, max_length=2000)


def public_organization(row):
    return {field: row.get(field, "") for field in ("_id", "name", "kind", "website", "verification")}


def _approved(org):
    if org.get("verification") != "approved":
        raise HTTPException(409, "Both organizations need platform approval before starting or accepting collaboration.")


def _actual_member(db, org_id, user, session=None):
    """An administrator cannot impersonate the other organization's consent."""
    verified(user)
    member = db.recruitment_memberships.find_one(
        {"_id": key(org_id, user_id(user)), "active": True}, session=session)
    if not member or member.get("role") not in {"owner", "recruiter"}:
        raise HTTPException(403, "An authorized owner or recruiter of this organization must make this decision.")
    return member


def _pair(db, org_id, other_id, user, session=None, write=False):
    own, _ = org_access(db, org_id, user, write=write, session=session)
    if own["_id"] == other_id:
        raise HTTPException(422, "Choose a different organization.")
    other = get_record(db, "recruitment_organizations", other_id, session)
    if {own.get("kind"), other.get("kind")} != {"company", "college"}:
        raise HTTPException(422, "A partnership connects one company with one college.")
    company, college = (own, other) if own["kind"] == "company" else (other, own)
    if write:
        _actual_member(db, org_id, user, session)
        gate_resources(db, ["organization:" + other_id], session)
        _approved(own)
        _approved(other)
    return own, other, company, college


def partnership_id(company_id, college_id):
    return key("partnership", company_id, college_id)


def collaboration_id(opening_id, college_id):
    return key("collaboration", opening_id, college_id)


def require_partnership(db, company_id, college_id, session=None):
    if session is not None:
        gate_resources(db, ["organization:" + company_id, "organization:" + college_id,
                            "relationship:" + partnership_id(company_id, college_id)], session)
    row = db.recruitment_partnerships.find_one(
        {"_id": partnership_id(company_id, college_id), "status": "active"}, session=session)
    if not row:
        raise HTTPException(409, "The company and college must accept a partnership first.")
    for identifier in (company_id, college_id):
        _approved(get_record(db, "recruitment_organizations", identifier, session))
    return row


def require_collaboration(db, opening, college_id, session=None):
    require_partnership(db, opening["org_id"], college_id, session)
    row = db.recruitment_collaborations.find_one({
        "_id": collaboration_id(opening["_id"], college_id), "status": "active",
    }, session=session)
    if not row or opening.get("status") != "open":
        raise HTTPException(409, "Both organizations must accept this opening's interview request before referring students.")
    return row


def _page(collection, query, offset, limit):
    items = list(collection.find(query).sort([("created_at", -1), ("_id", -1)]).skip(offset).limit(limit))
    total = collection.count_documents(query)
    return {"items": items, "total": total, "offset": offset,
            "limit": limit, "has_more": offset + len(items) < total}


def _view(row, org_id, user, writable=True, policy=None):
    incoming = row["requested_by_org_id"] != org_id
    return {**row, **timing(row, policy or DEFAULTS), "direction": "incoming" if incoming else "outgoing",
            "can_respond": writable and row["status"] == "pending" and incoming and row["requested_by"] != user_id(user),
            "can_end": (writable or admin(user)) and row["status"] in {"pending", "active"}}


def _writable(db, org_id, user):
    member = db.recruitment_memberships.find_one({"_id": key(org_id, user_id(user)), "active": True})
    return bool(user.get("email_verified") and member and member.get("role") in {"owner", "recruiter"})


@router.get("/partners/directory")
def directory(org_id: str = Query(min_length=1, max_length=128), q: str = Query("", max_length=120),
              offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100),
              db=Depends(partnership_db), user=Depends(require_user)):
    own, _ = org_access(db, org_id, user)
    query = {"kind": "college" if own["kind"] == "company" else "company", "verification": "approved"}
    if q.strip():
        query["name"] = {"$regex": re.escape(q.strip()), "$options": "i"}
    result = _page(db.recruitment_organizations, query, offset, limit)
    items = []
    for row in result["items"]:
        company_id, college_id = (org_id, row["_id"]) if own["kind"] == "company" else (row["_id"], org_id)
        connection = db.recruitment_partnerships.find_one({"_id": partnership_id(company_id, college_id)})
        items.append({**public_organization(row), "partnership_status": connection["status"] if connection else "not_connected",
                      "partnership_id": connection["_id"] if connection else None,
                      "direction": ("outgoing" if connection["requested_by_org_id"] == org_id else "incoming") if connection else None})
    return {**result, "items": items}


@router.get("/organizations/{org_id}/partnerships")
def partnerships(org_id: str, offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100),
                 db=Depends(partnership_db), user=Depends(require_user)):
    org_access(db, org_id, user)
    result = _page(db.recruitment_partnerships, {"organization_ids": org_id}, offset, limit)
    writable = _writable(db, org_id, user)
    return {**result, "items": [_view(row, org_id, user, writable, workflow_policy(db)) for row in result["items"]]}


@router.get("/partnerships/admin")
def partnership_oversight(offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100),
                          db=Depends(partnership_db), user=Depends(require_user)):
    require_admin(user)
    result = _page(db.recruitment_partnerships, {}, offset, limit)
    return {**result, "items": [{**row, "can_respond": False, "can_end": row["status"] in {"pending", "active"}}
                                for row in result["items"]]}


@router.post("/organizations/{org_id}/partnerships", status_code=201)
def request_partnership(org_id: str, body: PartnershipRequest, db=Depends(partnership_db), user=Depends(require_user)):
    def create(session):
        _, _, company, college = _pair(db, org_id, body.partner_org_id, user, session, write=True)
        identifier = partnership_id(company["_id"], college["_id"])
        gate_resources(db, ["partnership:" + identifier], session)
        current = db.recruitment_partnerships.find_one({"_id": identifier}, session=session)
        if current and current["status"] in {"pending", "active"}:
            raise HTTPException(409, "This partnership is already active or waiting for a reply.")
        row = {"_id": identifier, "company_id": company["_id"], "company_name": company["name"],
               "college_id": college["_id"], "college_name": college["name"],
               "organization_ids": [company["_id"], college["_id"]], "requested_by_org_id": org_id,
               "requested_by": user_id(user), "message": body.message, "status": "pending",
               "version": current["version"] + 1 if current else 0, "created_at": now(),
               "history": (current.get("history", []) if current else []) + [{"action": "requested", "at": now(), "by": user_id(user), "org_id": org_id, "message": body.message}]}
        row["response_due_at"] = now() + timedelta(days=workflow_policy(db, session)["response_days"])
        db.recruitment_partnerships.replace_one({"_id": identifier}, row, upsert=True, session=session)
        audit(db, user, "partnership_requested", identifier, org_id, session=session)
        return _view(row, org_id, user, policy=workflow_policy(db, session))
    return transact(db, create)


def _decide(db, collection, identifier, body, user, session):
    gate_resources(db, ["relationship:" + identifier], session)
    row = get_record(db, collection, identifier, session)
    if body.org_id not in row["organization_ids"]:
        raise HTTPException(404, "Request not found for this organization.")
    platform_end = admin(user) and body.action == "end"
    if platform_end:
        verified(user)
        for org_id in row["organization_ids"]:
            gate_resources(db, ["organization:" + org_id], session)
    else:
        org_access(db, body.org_id, user, write=True, session=session)
        _actual_member(db, body.org_id, user, session)
    if row["version"] != body.version:
        raise HTTPException(409, "This request changed. Refresh before deciding.")
    if body.action in {"accept", "decline"}:
        if row["requested_by_org_id"] == body.org_id or row["requested_by"] == user_id(user):
            raise HTTPException(403, "The other organization's authorized representative must reply.")
        if row["status"] != "pending":
            raise HTTPException(409, "Only pending requests can be accepted or declined.")
        for org_id in row["organization_ids"]:
            gate_resources(db, ["organization:" + org_id], session)
            if body.action == "accept":
                _approved(get_record(db, "recruitment_organizations", org_id, session))
    elif row["status"] not in {"pending", "active"}:
        raise HTTPException(409, "This relationship has already ended.")
    status = {"accept": "active", "decline": "declined", "end": "ended"}[body.action]
    changes = {"status": status, "updated_at": now(), "response": body.message, "responded_by": user_id(user)}
    result = db[collection].update_one({"_id": identifier, "version": body.version}, {
        "$set": changes, "$inc": {"version": 1},
        "$push": {"history": {"action": body.action, "by": user_id(user), "at": now(), "message": body.message}},
    }, session=session)
    if not result.modified_count:
        raise HTTPException(409, "This request changed. Refresh before deciding.")
    return {**row, **changes, "version": body.version + 1}


@router.post("/partnerships/{identifier}/actions")
def decide_partnership(identifier: str, body: PartnershipAction, db=Depends(partnership_db), user=Depends(require_user)):
    def decide(session):
        row = _decide(db, "recruitment_partnerships", identifier, body, user, session)
        if row["status"] != "active":
            db.recruitment_collaborations.update_many({"partnership_id": identifier, "status": {"$in": ["pending", "active"]}},
                {"$set": {"status": "ended", "updated_at": now()}, "$inc": {"version": 1}}, session=session)
            db.recruitment_openings.update_many({"org_id": row["company_id"], "partner_college_ids": row["college_id"]},
                {"$pull": {"partner_college_ids": row["college_id"]}, "$inc": {"version": 1}}, session=session)
        audit(db, user, "partnership_" + body.action, identifier, body.org_id, session=session)
        return _view(row, body.org_id, user, policy=workflow_policy(db, session))
    return transact(db, decide)


@router.get("/organizations/{org_id}/partner-opportunities")
def opportunities(org_id: str, offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100),
                  company_id: str | None = None, db=Depends(partnership_db), user=Depends(require_user)):
    org, _ = org_access(db, org_id, user, kind="college")
    _approved(org)
    connections = list(db.recruitment_partnerships.find({"college_id": org_id, "status": "active"}))
    companies = [row["company_id"] for row in connections]
    # A suspended company never remains visible merely because its connection is active.
    companies = [row["_id"] for row in db.recruitment_organizations.find({"_id": {"$in": companies}, "verification": "approved"}, {"_id": 1})]
    if company_id:
        if company_id not in companies:
            raise HTTPException(404, "An active company partnership was not found.")
        companies = [company_id]
    result = _page(db.recruitment_openings, {"org_id": {"$in": companies}, "status": "open"}, offset, limit)
    allowed = ("_id", "org_id", "title", "domain", "experience", "skills", "description", "instructions", "status")
    return {**result, "items": [{field: row.get(field) for field in allowed} for row in result["items"]]}


@router.get("/organizations/{org_id}/collaborations")
def collaborations(org_id: str, offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100),
                   db=Depends(partnership_db), user=Depends(require_user)):
    org_access(db, org_id, user)
    result = _page(db.recruitment_collaborations, {"organization_ids": org_id}, offset, limit)
    writable = _writable(db, org_id, user)
    return {**result, "items": [_view(row, org_id, user, writable, workflow_policy(db)) for row in result["items"]]}


@router.post("/organizations/{org_id}/collaborations", status_code=201)
def request_collaboration(org_id: str, body: CollaborationRequest, db=Depends(partnership_db), user=Depends(require_user)):
    def create(session):
        _, _, company, college = _pair(db, org_id, body.partner_org_id, user, session, write=True)
        partnership = require_partnership(db, company["_id"], college["_id"], session)
        opening = get_record(db, "recruitment_openings", body.opening_id, session)
        if opening["org_id"] != company["_id"] or opening.get("status") != "open":
            raise HTTPException(404, "Open hiring role not found for this company.")
        identifier = collaboration_id(opening["_id"], college["_id"])
        gate_resources(db, ["relationship:" + partnership["_id"], "opening:" + opening["_id"], "relationship:" + identifier], session)
        current = db.recruitment_collaborations.find_one({"_id": identifier}, session=session)
        if current and current["status"] in {"pending", "active"}:
            raise HTTPException(409, "This opening's interview request is already active or waiting for a reply.")
        row = {"_id": identifier, "partnership_id": partnership["_id"], "company_id": company["_id"], "company_name": company["name"],
               "college_id": college["_id"], "college_name": college["name"], "opening_id": opening["_id"], "opening_title": opening["title"],
               "organization_ids": [company["_id"], college["_id"]], "requested_by_org_id": org_id, "requested_by": user_id(user),
               "message": body.message, "status": "pending", "version": current["version"] + 1 if current else 0, "created_at": now(),
               "history": (current.get("history", []) if current else []) + [{"action": "requested", "at": now(), "by": user_id(user), "org_id": org_id, "message": body.message}]}
        row["response_due_at"] = now() + timedelta(days=workflow_policy(db, session)["response_days"])
        db.recruitment_collaborations.replace_one({"_id": identifier}, row, upsert=True, session=session)
        audit(db, user, "collaboration_requested", identifier, org_id, session=session)
        return _view(row, org_id, user, policy=workflow_policy(db, session))
    return transact(db, create)


@router.post("/collaborations/{identifier}/actions")
def decide_collaboration(identifier: str, body: PartnershipAction, db=Depends(partnership_db), user=Depends(require_user)):
    def decide(session):
        before = get_record(db, "recruitment_collaborations", identifier, session)
        gate_resources(db, ["relationship:" + before["partnership_id"], "opening:" + before["opening_id"]], session)
        opening = get_record(db, "recruitment_openings", before["opening_id"], session)
        if body.action == "accept":
            require_partnership(db, before["company_id"], before["college_id"], session)
            if opening.get("status") != "open":
                raise HTTPException(409, "This hiring opening is closed.")
        row = _decide(db, "recruitment_collaborations", identifier, body, user, session)
        operation = "$addToSet" if row["status"] == "active" else "$pull"
        db.recruitment_openings.update_one({"_id": opening["_id"]}, {
            operation: {"partner_college_ids": row["college_id"]}, "$inc": {"version": 1},
        }, session=session)
        audit(db, user, "collaboration_" + body.action, identifier, body.org_id, session=session)
        return _view(row, body.org_id, user, policy=workflow_policy(db, session))
    return transact(db, decide)
