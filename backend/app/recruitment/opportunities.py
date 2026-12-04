"""Company interviewer engagements and consented, private professional applications."""
from typing import Literal
import re
from copy import deepcopy

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, field_validator

from app.recruitment.core import audit, gate_resources, get_record, identifier, key, now, org_access, transact, user_id, verified
from app.recruitment.schemas import Input, Criterion
from app.routes.auth import require_user
from app.routes.recruitment import recruitment_db

router = APIRouter(prefix="/recruitment", tags=["interviewer opportunities"])


class Opportunity(Input):
    title: str = Field(min_length=3, max_length=160)
    domain: str = Field(min_length=2, max_length=80)
    expertise: list[str] = Field(min_length=1, max_length=20)
    min_experience_years: int = Field(strict=True, ge=0, le=60)
    description: str = Field(min_length=30, max_length=4000)
    planned_interviews: int = Field(strict=True, ge=1, le=10000)
    opening_id: str = Field(min_length=1, max_length=100)
    fee_per_interview_minor: int = Field(strict=True, ge=1, le=100000000)
    currency: Literal["INR"] = "INR"
    currency_decimals: Literal[2] = 2

    @field_validator("expertise")
    @classmethod
    def skills(cls, value):
        if any(not item.strip() or len(item) > 80 for item in value):
            raise ValueError("Use expertise names of 1–80 characters")
        return list(dict.fromkeys(item.strip() for item in value))


class OpportunityStatus(Input):
    version: int = Field(ge=0)
    status: Literal["open", "closed"]


class Application(Input):
    note: str = Field(min_length=20, max_length=2000)
    conflict_clear: Literal[True]
    share_consent: Literal[True]
    version: int | None = Field(default=None, ge=0)
    opportunity_version: int = Field(strict=True, ge=0)
    accept_terms: Literal[True]

    @field_validator("conflict_clear", "share_consent", "accept_terms", mode="before")
    @classmethod
    def explicit_consent(cls, value):
        if value is not True:
            raise ValueError("Explicit confirmation is required")
        return value


class ApplicationAction(Input):
    version: int = Field(ge=0)
    action: Literal["accept", "shortlist", "decline", "withdraw"]


def allocation_terms(row):
    """The public rate, volume and evaluation brief that an applicant agrees to."""
    fields = ("opening_id", "opening_title", "domain", "planned_interviews", "fee_per_interview_minor",
              "total_fee_minor", "currency", "currency_decimals", "evaluation_criteria", "evaluation_instructions")
    return {field: deepcopy(row.get(field)) for field in fields}


def terms_complete(row):
    """Old posts remain readable, but cannot silently become paid work orders."""
    fee, count = row.get("fee_per_interview_minor"), row.get("planned_interviews")
    if not (row.get("opening_id") and type(fee) is int and 1 <= fee <= 100000000
            and type(count) is int and 1 <= count <= 10000 and row.get("total_fee_minor") == fee * count
            and row.get("currency") == "INR" and row.get("currency_decimals") == 2
            and row.get("evaluation_instructions") and row.get("evaluation_criteria")):
        return False
    try:
        criteria = [Criterion.model_validate(value) for value in row["evaluation_criteria"]]
        return 1 <= len(criteria) <= 12 and len({value.id for value in criteria}) == len(criteria)
    except (ValueError, TypeError):
        return False


def require_posted_terms(row):
    if not terms_complete(row):
        raise HTTPException(409, "This older posting has no complete compensation and evaluation brief. Close it and publish a new posting before accepting applications.")


def company_access(db, org_id, user, write=False, session=None):
    organization, role = org_access(db, org_id, user, write=write, kind="company", session=session)
    if organization.get("verification") != "approved":
        raise HTTPException(403, "Platform approval is required before recruiting interviewers.")
    return organization, role


def professional_access(db, user, session=None):
    verified(user)
    profile = db.recruitment_professionals.find_one({"_id": user_id(user)}, session=session)
    if not profile or profile.get("status") != "approved":
        raise HTTPException(403, "Complete platform interviewer verification before applying for work.")
    return profile


def independent(db, org_id, professional_id, session=None):
    if db.recruitment_memberships.find_one({"_id": key(org_id, professional_id), "active": True}, session=session):
        raise HTTPException(409, "Company team members cannot apply as independent interviewers for their own company.")


def matching(profile, opportunity):
    expertise = {item.casefold() for item in profile.get("expertise", [])}
    return (opportunity["domain"].casefold() in expertise
            and {item.casefold() for item in opportunity["expertise"]}.issubset(expertise)
            and profile.get("experience_years", 0) >= opportunity["min_experience_years"])


def opportunity_view(row, company=None):
    fields = ("_id", "org_id", "company_name", "title", "domain", "expertise", "min_experience_years",
              "description", "planned_interviews", "opening_id", "opening_title", "status", "version", "created_at", "updated_at",
              "fee_per_interview_minor", "total_fee_minor", "currency", "currency_decimals", "evaluation_criteria", "evaluation_instructions",
              "allocated_interviewer_id", "allocated_interviewer_name", "allocated_application_id", "allocated_at", "booked_interviews", "allocation_snapshot")
    result = {field: row.get(field) for field in fields}
    result["terms_complete"] = terms_complete(row)
    result["remaining_interviews"] = max(0, (row.get("planned_interviews") or 0) - (row.get("booked_interviews") or 0))
    result["mode"] = "test"
    if company:
        result["company_name"] = company["name"]
        result["company_verified"] = company.get("verification") == "approved"
    return result


def professional_snapshot(profile):
    return {name: profile.get(name) for name in ("name", "headline", "experience_years", "expertise", "professional_url")}


def eligible_applicant(db, row, session=None, opportunity=None):
    profile = db.recruitment_professionals.find_one({"_id": row["interviewer_id"]}, session=session)
    uid = row["interviewer_id"]
    account = db.users.find_one({"_id": ObjectId(uid)}, {"email_verified": 1}, session=session) if ObjectId.is_valid(uid) else None
    if not profile or profile.get("status") != "approved" or not account or account.get("email_verified") is not True:
        return False
    return (not opportunity or matching(profile, opportunity)) and db.recruitment_memberships.find_one(
        {"_id": key(row["org_id"], uid), "active": True}, session=session) is None


def application_view(row):
    return {name: row.get(name) for name in ("_id", "opportunity_id", "org_id", "company_name", "opportunity_title",
            "interviewer_id", "professional", "note", "status", "version", "created_at", "updated_at", "opportunity_version",
            "accept_terms", "terms_accepted_at", "terms_snapshot", "allocation_snapshot", "allocated_at")}


def page(db, collection, query, offset, limit):
    rows = list(db[collection].find(query).sort([("created_at", -1), ("_id", -1)]).skip(offset).limit(limit))
    total = db[collection].count_documents(query)
    return {"items": rows, "offset": offset, "limit": limit, "total": total, "has_more": offset + len(rows) < total}


def preferred_interviewer_ids(db, org_id):
    """A shortlist suggests interviewers; booking still rechecks every eligibility rule."""
    return {row["interviewer_id"] for row in db.recruitment_interviewer_applications.find(
        {"org_id": org_id, "status": "shortlisted"}, {"interviewer_id": 1})}


@router.get("/organizations/{org_id}/interviewer-opportunities")
def company_opportunities(org_id: str, offset: int = Query(0, ge=0, le=1000000), limit: int = Query(20, ge=1, le=100),
                          db=Depends(recruitment_db), user=Depends(require_user)):
    organization, _ = company_access(db, org_id, user)
    result = page(db, "recruitment_interviewer_opportunities", {"org_id": org_id}, offset, limit)
    result["items"] = [opportunity_view(row, organization) for row in result["items"]]
    return result


@router.post("/organizations/{org_id}/interviewer-opportunities", status_code=201)
def create_opportunity(org_id: str, body: Opportunity, db=Depends(recruitment_db), user=Depends(require_user)):
    def create(session):
        organization, _ = company_access(db, org_id, user, write=True, session=session)
        opening = get_record(db, "recruitment_openings", body.opening_id, session)
        if opening["org_id"] != org_id:
            raise HTTPException(404, "Hiring opening not found.")
        if opening["status"] != "open":
            raise HTTPException(409, "Choose an open hiring role.")
        if opening["domain"].casefold() != body.domain.casefold():
            raise HTTPException(422, "Use the linked hiring role's interview domain.")
        if db.recruitment_interviewer_opportunities.find_one({"org_id": org_id, "title_key": body.title.casefold(), "status": "open"}, session=session):
            raise HTTPException(409, "An open interviewer request already uses this title.")
        row = {"_id": identifier(), **body.model_dump(), "title_key": body.title.casefold(), "org_id": org_id,
               "company_name": organization["name"], "opening_title": opening["title"],
               "total_fee_minor": body.fee_per_interview_minor * body.planned_interviews,
               "evaluation_criteria": deepcopy(opening.get("criteria")), "evaluation_instructions": opening.get("instructions"),
               "status": "open", "version": 0, "created_at": now(), "created_by": user_id(user)}
        require_posted_terms(row)
        db.recruitment_interviewer_opportunities.insert_one(row, session=session)
        audit(db, user, "interviewer_opportunity_created", row["_id"], org_id, session=session)
        return opportunity_view(row, organization)
    return transact(db, create)


@router.post("/interviewer-opportunities/{opportunity_id}/status")
def opportunity_status(opportunity_id: str, body: OpportunityStatus, db=Depends(recruitment_db), user=Depends(require_user)):
    def change(session):
        row = get_record(db, "recruitment_interviewer_opportunities", opportunity_id, session)
        gate_resources(db, ["opportunity:" + opportunity_id], session)
        company_access(db, row["org_id"], user, write=True, session=session)
        if row["version"] != body.version:
            raise HTTPException(409, "This interviewer request changed. Refresh before retrying.")
        if row["status"] == "allocated" or row.get("allocated_application_id"):
            raise HTTPException(409, "This posting has already been allocated. Manage its candidate interviews instead of reopening or replacing the agreed work.")
        if body.status == "open":
            require_posted_terms(row)
        if row["status"] == body.status:
            return {"message": "The interviewer request already has this status."}
        if body.status == "open" and db.recruitment_interviewer_opportunities.find_one(
                {"org_id": row["org_id"], "title_key": row["title_key"], "status": "open", "_id": {"$ne": row["_id"]}}, session=session):
            raise HTTPException(409, "Another open interviewer request already uses this title.")
        result = db.recruitment_interviewer_opportunities.update_one({"_id": row["_id"], "version": body.version},
            {"$set": {"status": body.status, "updated_at": now()}, "$inc": {"version": 1}}, session=session)
        if result.modified_count != 1:
            raise HTTPException(409, "This request changed. Refresh before retrying.")
        audit(db, user, "interviewer_opportunity_" + body.status, row["_id"], row["org_id"], session=session)
        return {"message": "Interviewer request " + body.status + ". Existing interviews keep their agreed assignments."}
    return transact(db, change)


@router.get("/interviewer-opportunities")
def opportunity_board(q: str = Query("", max_length=120), offset: int = Query(0, ge=0, le=1000000),
                      limit: int = Query(20, ge=1, le=100), db=Depends(recruitment_db), user=Depends(require_user)):
    profile = professional_access(db, user)
    pipeline = [{"$match": {"status": "open"}}, {"$lookup": {"from": "recruitment_organizations",
        "localField": "org_id", "foreignField": "_id", "as": "company"}}, {"$unwind": "$company"},
        {"$match": {"company.kind": "company", "company.verification": "approved"}},
        {"$lookup": {"from": "recruitment_memberships", "let": {"company_id": "$org_id"}, "pipeline": [
            {"$match": {"$expr": {"$and": [{"$eq": ["$org_id", "$$company_id"]},
                {"$eq": ["$user_id", user_id(user)]}, {"$eq": ["$active", True]}]}}}], "as": "own_membership"}},
        {"$match": {"own_membership": {"$eq": []}}}]
    if q.strip():
        literal = {"$regex": re.escape(q.strip()), "$options": "i"}
        pipeline.append({"$match": {"$or": [{field: literal} for field in ("title", "domain", "expertise", "company.name")]}})
    pipeline.append({"$facet": {"items": [{"$sort": {"created_at": -1, "_id": -1}}, {"$skip": offset}, {"$limit": limit}],
                                "count": [{"$count": "total"}]}})
    result = next(iter(db.recruitment_interviewer_opportunities.aggregate(pipeline)), {"items": [], "count": []})
    rows = result["items"]
    total = result["count"][0]["total"] if result["count"] else 0
    items = []
    for row in rows:
        output = opportunity_view(row, row["company"])
        output["matches_requirements"] = matching(profile, row)
        application = db.recruitment_interviewer_applications.find_one({"_id": key(row["_id"], user_id(user))})
        output["my_application"] = application_view(application) if application else None
        items.append(output)
    return {"items": items, "offset": offset, "limit": limit, "total": total, "has_more": offset + len(rows) < total}


@router.get("/interviewer-applications/mine")
def my_applications(offset: int = Query(0, ge=0, le=1000000), limit: int = Query(20, ge=1, le=100),
                    db=Depends(recruitment_db), user=Depends(require_user)):
    verified(user)
    result = page(db, "recruitment_interviewer_applications", {"interviewer_id": user_id(user)}, offset, limit)
    result["items"] = [application_view(row) for row in result["items"]]
    return result


@router.get("/work-allocations")
def work_allocations(org_id: str | None = Query(None, max_length=100), opening_id: str | None = Query(None, max_length=100),
                     offset: int = Query(0, ge=0, le=1000000), limit: int = Query(20, ge=1, le=100),
                     db=Depends(recruitment_db), user=Depends(require_user)):
    """A company sees its awards; an expert sees only work awarded to them."""
    verified(user)
    query = {"status": "allocated"}
    company = None
    if org_id:
        company, _ = company_access(db, org_id, user)
        query["org_id"] = org_id
    else:
        query["allocated_interviewer_id"] = user_id(user)
    if opening_id:
        query["opening_id"] = opening_id
    result = page(db, "recruitment_interviewer_opportunities", query, offset, limit)
    items = []
    for row in result["items"]:
        output = opportunity_view(row, company)
        profile = db.recruitment_professionals.find_one({"_id": row.get("allocated_interviewer_id")}) or {}
        output["interviewer_profile"] = {field: profile.get(field) for field in ("name", "headline", "availability", "expertise", "status")}
        output["currently_eligible"] = eligible_applicant(db, {"interviewer_id": row.get("allocated_interviewer_id"), "org_id": row["org_id"]}, opportunity=row)
        items.append(output)
    result["items"] = items
    return result


@router.post("/interviewer-opportunities/{opportunity_id}/applications", status_code=201)
def apply_opportunity(opportunity_id: str, body: Application, db=Depends(recruitment_db), user=Depends(require_user)):
    def apply(session):
        row = get_record(db, "recruitment_interviewer_opportunities", opportunity_id, session)
        gate_resources(db, ["organization:" + row["org_id"], "opportunity:" + opportunity_id, "interviewer:" + user_id(user)], session)
        company = get_record(db, "recruitment_organizations", row["org_id"], session)
        if company.get("kind") != "company" or company.get("verification") != "approved" or row["status"] != "open":
            raise HTTPException(409, "This company is not currently accepting interviewer applications.")
        require_posted_terms(row)
        if body.opportunity_version != row["version"]:
            raise HTTPException(409, "The posting changed. Read its current volume, compensation and evaluation brief before applying.")
        opening = get_record(db, "recruitment_openings", row["opening_id"], session)
        if opening["org_id"] != row["org_id"] or opening["status"] != "open":
            raise HTTPException(409, "This hiring role is no longer accepting interviewer applications.")
        profile = professional_access(db, user, session)
        independent(db, row["org_id"], user_id(user), session)
        if not matching(profile, row):
            raise HTTPException(422, "This request needs matching domain, required verified expertise and the stated experience.")
        app_id = key(opportunity_id, user_id(user))
        previous = db.recruitment_interviewer_applications.find_one({"_id": app_id}, session=session)
        if previous and (previous["status"] != "withdrawn" or body.version != previous["version"]):
            raise HTTPException(409, "You already applied, or this application changed. Refresh to see its status.")
        application = {"_id": app_id, "opportunity_id": opportunity_id, "org_id": row["org_id"],
            "company_name": company["name"], "opportunity_title": row["title"], "interviewer_id": user_id(user),
            "professional": professional_snapshot(profile), "note": body.note, "conflict_clear": True, "consented_at": now(),
            "accept_terms": True, "opportunity_version": row["version"], "terms_accepted_at": now(), "terms_snapshot": allocation_terms(row),
            "status": "applied", "version": previous["version"] + 1 if previous else 0,
            "created_at": previous["created_at"] if previous else now(), "updated_at": now()}
        db.recruitment_interviewer_applications.replace_one({"_id": app_id}, application, upsert=True, session=session)
        audit(db, user, "interviewer_application_submitted", app_id, row["org_id"], session=session)
        return application_view(application)
    return transact(db, apply)


@router.get("/interviewer-opportunities/{opportunity_id}/applications")
def opportunity_applications(opportunity_id: str, offset: int = Query(0, ge=0, le=1000000), limit: int = Query(20, ge=1, le=100),
                             db=Depends(recruitment_db), user=Depends(require_user)):
    row = get_record(db, "recruitment_interviewer_opportunities", opportunity_id)
    company_access(db, row["org_id"], user)
    result = page(db, "recruitment_interviewer_applications", {"opportunity_id": opportunity_id, "org_id": row["org_id"]}, offset, limit)
    result["items"] = [{**application_view(application), "currently_eligible": eligible_applicant(db, application, opportunity=row)} for application in result["items"]]
    return result


@router.post("/interviewer-applications/{application_id}/actions")
def application_action(application_id: str, body: ApplicationAction, db=Depends(recruitment_db), user=Depends(require_user)):
    def change(session):
        application = get_record(db, "recruitment_interviewer_applications", application_id, session)
        gate_resources(db, ["opportunity:" + application["opportunity_id"], "interviewer:" + application["interviewer_id"]], session)
        opportunity = get_record(db, "recruitment_interviewer_opportunities", application["opportunity_id"], session)
        if opportunity["org_id"] != application["org_id"]:
            raise HTTPException(404, "Application not found.")
        if body.action == "withdraw":
            verified(user)
            if application["interviewer_id"] != user_id(user):
                raise HTTPException(404, "Application not found.")
        else:
            company_access(db, application["org_id"], user, write=True, session=session)
            if application["interviewer_id"] == user_id(user):
                raise HTTPException(403, "Another company team member must review your own application.")
        if application["version"] != body.version:
            raise HTTPException(409, "The application changed. Refresh before retrying.")
        if application["status"] not in {"applied", "shortlisted"}:
            raise HTTPException(409, "This application is no longer active.")
        if body.action in {"shortlist", "accept"}:
            if opportunity["status"] != "open" or not eligible_applicant(db, application, session, opportunity):
                raise HTTPException(409, "Only currently verified, independent interviewers on an open posting can be accepted.")
        if body.action == "accept":
            # A commercial award belongs to the actual company owner, even when
            # an administrator can otherwise oversee company records.
            owner = db.recruitment_memberships.find_one({"_id": key(application["org_id"], user_id(user)), "active": True}, session=session)
            if not owner or owner.get("role") != "owner":
                raise HTTPException(403, "The company owner must accept the posted compensation and allocate this work.")
            require_posted_terms(opportunity)
            terms = allocation_terms(opportunity)
            if application.get("accept_terms") is not True or application.get("terms_snapshot") != terms:
                raise HTTPException(409, "The interviewer must apply again after reading the complete posted compensation and evaluation brief.")
            opening = get_record(db, "recruitment_openings", opportunity["opening_id"], session)
            if opening["org_id"] != opportunity["org_id"] or opening["status"] != "open":
                raise HTTPException(409, "This hiring role is no longer open for work allocation.")
            stamp = now()
            allocated = db.recruitment_interviewer_opportunities.update_one(
                {"_id": opportunity["_id"], "version": opportunity["version"], "status": "open"},
                {"$set": {"status": "allocated", "allocated_interviewer_id": application["interviewer_id"],
                          "allocated_interviewer_name": application["professional"]["name"], "allocated_application_id": application_id,
                          "allocated_at": stamp, "allocated_by": user_id(user), "updated_at": stamp,
                          "allocation_snapshot": terms, "booked_interviews": 0}, "$inc": {"version": 1}}, session=session)
            if allocated.modified_count != 1:
                raise HTTPException(409, "This work has already changed or been allocated. Refresh before retrying.")
            for other in db.recruitment_interviewer_applications.find({"opportunity_id": opportunity["_id"],
                    "_id": {"$ne": application_id}, "status": {"$in": ["applied", "shortlisted"]}}, session=session):
                db.recruitment_interviewer_applications.update_one({"_id": other["_id"], "version": other["version"]},
                    {"$set": {"status": "not_selected", "updated_at": stamp}, "$inc": {"version": 1}}, session=session)
        status = {"accept": "accepted", "shortlist": "shortlisted", "decline": "declined", "withdraw": "withdrawn"}[body.action]
        values = {"status": status, "updated_at": now()}
        if body.action == "accept":
            values.update(allocation_snapshot=terms, allocated_at=stamp)
        result = db.recruitment_interviewer_applications.update_one({"_id": application_id, "version": body.version},
            {"$set": values, "$inc": {"version": 1}}, session=session)
        if result.modified_count != 1:
            raise HTTPException(409, "The application changed. Refresh before retrying.")
        audit(db, user, "interviewer_application_" + status, application_id, application["org_id"], session=session)
        if body.action == "accept":
            return {"message": "Work allocated to " + application["professional"]["name"] + ". Schedule candidates against this accepted posting. All financial records remain in test mode.",
                    "allocation_id": opportunity["_id"], "allocation_snapshot": terms}
        return {"message": "Application " + status + "."}
    return transact(db, change)
