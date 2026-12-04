"""Add explicit synthetic partnership/work examples without resetting demo edits."""
from copy import deepcopy
from datetime import timedelta

from bson import ObjectId

WORKFLOWS_VERSION = 1


def upgrade_demo_workflows(db, manifest, stamp):
    from app.demo_data import DEMO_SEED, ensure_demo_database

    ensure_demo_database(db)
    if (manifest.get("_id") != DEMO_SEED or manifest.get("demo_seed") != DEMO_SEED
            or manifest.get("status") != "ready" or manifest.get("database") != db.name):
        raise ValueError("Workflow examples require this database's ready demo ownership marker.")
    if manifest.get("workflows_version", 0) >= WORKFLOWS_VERSION:
        return manifest
    recruitment = manifest.get("recruitment") or {}
    # Older/incomplete demo packs without recruitment identities are preserved;
    # only the known, complete fixture pack can receive relationship examples.
    if not recruitment.get("company_id") or not recruitment.get("college_id"):
        return manifest
    from app.recruitment.core import key
    # Use the same deterministic identifiers without importing route modules or
    # opening an unrelated application database during a pure seed operation.
    def partnership_id(company_id, college_id):
        return key("partnership", company_id, college_id)

    def collaboration_id(opening_id, college_id):
        return key("collaboration", opening_id, college_id)

    with db.client.start_session() as session:
        with session.start_transaction():
            current = db.demo_seed_manifests.find_one({"_id": DEMO_SEED}, session=session)
            if not current or current.get("status") != "ready" or current.get("demo_seed") != DEMO_SEED:
                raise ValueError("Demo ownership changed; workflow examples were not added.")
            if current.get("workflows_version", 0) >= WORKFLOWS_VERSION:
                return current
            if current.get("recruitment") != recruitment:
                raise ValueError("Demo recruitment references changed; retry after setup finishes.")
            people = {}
            for role in ("company", "college", "admin", "interviewer"):
                identifier = current.get("accounts", {}).get(role, {}).get("id", "")
                if not ObjectId.is_valid(identifier):
                    raise ValueError("A seeded workflow account is missing; upgrade refused.")
                person = db.users.find_one({"_id": ObjectId(identifier)}, session=session)
                if not person or person.get("demo_seed") != DEMO_SEED or person.get("demo_role") != role:
                    raise ValueError("An account is missing demo ownership; workflow upgrade refused.")
                people[role] = person
            company_id, college_id = recruitment["company_id"], recruitment["college_id"]
            organizations = {}
            for identifier, kind in ((company_id, "company"), (college_id, "college")):
                row = db.recruitment_organizations.find_one({"_id": identifier}, session=session)
                if not row or row.get("demo_seed") != DEMO_SEED or row.get("kind") != kind:
                    raise ValueError("An organization is missing demo ownership; workflow upgrade refused.")
                organizations[kind] = row
            company, college = organizations["company"], organizations["college"]
            pair_id = partnership_id(company_id, college_id)
            stamp_created = stamp - timedelta(days=2)
            notice = "We would like to interview your shortlisted computer science students for our Junior Backend Developer role."
            pair = {"_id": pair_id, "company_id": company_id, "company_name": company["name"],
                    "college_id": college_id, "college_name": college["name"],
                    "organization_ids": [company_id, college_id], "requested_by_org_id": company_id,
                    "requested_by": str(people["company"]["_id"]), "message": notice, "status": "active", "version": 1,
                    "created_at": stamp_created, "updated_at": stamp_created + timedelta(hours=1),
                    "responded_by": str(people["college"]["_id"]), "response": "Our placement team accepts the partnership and will refer students who give consent.",
                    "history": [{"action": "requested", "by": str(people["company"]["_id"]), "at": stamp_created, "message": notice},
                                {"action": "accept", "by": str(people["college"]["_id"]), "at": stamp_created + timedelta(hours=1), "message": notice}]}
            planned = [("recruitment_partnerships", pair)]
            existing_pair = db.recruitment_partnerships.find_one({"_id": pair_id}, session=session)
            approved = all(row.get("verification") == "approved" for row in organizations.values())
            pair_active = approved and (existing_pair is None or existing_pair.get("status") == "active")
            jobs = []
            for identifier in recruitment.get("opening_ids", []):
                job = db.recruitment_openings.find_one({"_id": identifier}, session=session)
                if not job or job.get("demo_seed") != DEMO_SEED or job.get("org_id") != company_id:
                    raise ValueError("A hiring role is missing demo ownership; workflow upgrade refused.")
                if job.get("status") == "open":
                    jobs.append(job)
            collaborations = []
            if pair_active:
                for job in jobs:
                    # Removing a college or closing an opening is an intentional
                    # tester edit. Do not restore it during this upgrade.
                    if college_id not in job.get("partner_college_ids", []):
                        continue
                    row = {**deepcopy(pair), "_id": collaboration_id(job["_id"], college_id),
                           "partnership_id": pair_id, "opening_id": job["_id"], "opening_title": job["title"],
                           "message": "Please arrange technical interviews for our screened students.",
                           "response": "Our placement team accepts. Each student will choose whether to share their profile."}
                    planned.append(("recruitment_collaborations", row))
                    collaborations.append(row["_id"])
            if not approved:
                planned = []

            opportunity = None
            if company.get("verification") == "approved" and jobs:
                # A synthetic open vacancy gives the verified interviewer a
                # real application flow to try; no application is fabricated.
                job = jobs[0]
                inputs = {"title": "Backend technical interviewer", "domain": job["domain"],
                          "expertise": [job["domain"]], "min_experience_years": 2, "planned_interviews": 5,
                          "fee_per_interview_minor": 100000,
                          "description": "Conduct 30-minute Python and SQL interviews for early-career candidates. Use the agreed rubric and provide clear evidence and practical feedback.",
                          "opening_id": job["_id"]}
                opportunity = {"_id": key(DEMO_SEED, "interviewer-opportunity"), **inputs,
                               "title_key": inputs["title"].casefold(), "org_id": company_id,
                               "company_name": company["name"], "opening_title": job["title"], "status": "open", "version": 0,
                               "currency": "INR", "currency_decimals": 2, "total_fee_minor": 500000,
                               "evaluation_criteria": deepcopy(job.get("criteria", [])),
                               "evaluation_instructions": job.get("instructions", ""),
                               "created_at": stamp_created, "created_by": str(people["company"]["_id"])}
                planned.append(("recruitment_interviewer_opportunities", opportunity))

            # Complete conflict checks before inserting anything. Existing
            # marked relationship/opportunity changes remain untouched.
            additions = []
            for collection, row in planned:
                existing = db[collection].find_one({"_id": row["_id"]}, session=session)
                if existing and existing.get("demo_seed") != DEMO_SEED:
                    raise ValueError("A workflow fixture ID belongs to an unmarked record; nothing was changed.")
                if not existing:
                    additions.append((collection, {**row, "demo_seed": DEMO_SEED, "demo_workflow_version": WORKFLOWS_VERSION}))
            for collection, row in additions:
                db[collection].insert_one(row, session=session)
            updated = deepcopy(current)
            updated["workflows_version"] = WORKFLOWS_VERSION
            updated["workflow_examples"] = {"partnership_id": pair_id if approved else None,
                                            "collaboration_ids": collaborations,
                                            "interviewer_opportunity_id": opportunity["_id"] if opportunity else None,
                                            "notice": notice}
            updated["accounts"]["candidate"]["path"] = "/dashboard"
            db.demo_seed_manifests.replace_one({"_id": DEMO_SEED}, updated, session=session)
            return updated
