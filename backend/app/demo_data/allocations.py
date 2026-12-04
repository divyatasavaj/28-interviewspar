"""A clearly fictional work award, added without rewriting existing agreements."""
from copy import deepcopy
from datetime import timedelta

from bson import ObjectId

ALLOCATION_EXAMPLES_VERSION = 1


def upgrade_demo_allocations(db, manifest, stamp, *, fresh=False):
    from app.demo_data import DEMO_SEED, ensure_demo_database
    from app.recruitment.core import key

    ensure_demo_database(db)
    if (manifest.get("_id") != DEMO_SEED or manifest.get("demo_seed") != DEMO_SEED
            or manifest.get("status") != "ready" or manifest.get("database") != db.name):
        raise ValueError("Work-allocation examples require this database's ready ownership marker.")
    if manifest.get("allocation_examples_version", 0) >= ALLOCATION_EXAMPLES_VERSION:
        return manifest
    recruitment = manifest.get("recruitment") or {}
    if not recruitment.get("company_id") or not recruitment.get("opening_ids"):
        return manifest
    with db.client.start_session() as session:
        with session.start_transaction():
            current = db.demo_seed_manifests.find_one({"_id": DEMO_SEED}, session=session)
            if current != manifest:
                raise ValueError("Sample setup changed; retry after the other setup finishes.")
            company = db.recruitment_organizations.find_one({"_id": recruitment["company_id"]}, session=session)
            if not company or company.get("demo_seed") != DEMO_SEED:
                raise ValueError("Sample company ownership is missing; allocation upgrade refused.")
            people = {}
            for role in ("company", "interviewer"):
                identifier = current.get("accounts", {}).get(role, {}).get("id", "")
                if not ObjectId.is_valid(identifier):
                    raise ValueError("A sample account reference is invalid; allocation upgrade refused.")
                user = db.users.find_one({"_id": ObjectId(identifier)}, session=session)
                if not user or user.get("demo_seed") != DEMO_SEED or user.get("demo_role") != role:
                    raise ValueError("Sample account ownership is missing; allocation upgrade refused.")
                people[role] = user
            job = db.recruitment_openings.find_one({"_id": recruitment["opening_ids"][0]}, session=session)
            if not job or job.get("demo_seed") != DEMO_SEED or job.get("org_id") != company["_id"]:
                raise ValueError("Sample role ownership is missing; allocation upgrade refused.")
            profile = db.recruitment_professionals.find_one({"_id": str(people["interviewer"]["_id"])}, session=session)
            # A tester's suspension, closure, profile edit or verification change
            # must never be reversed by starting the sample again.
            if (company.get("verification") != "approved" or job.get("status") != "open" or job.get("version", 0) != 0
                    or not job.get("criteria") or not job.get("instructions")
                    or not profile or profile.get("demo_seed") != DEMO_SEED or profile.get("status") != "approved"
                    or not people["interviewer"].get("email_verified")):
                return manifest
            owner_id, expert_id = str(people["company"]["_id"]), str(people["interviewer"]["_id"])
            allocation_id = key(DEMO_SEED, "interviewer-allocation")
            app_id = key(allocation_id, expert_id)
            linked = []
            if fresh:
                linked = [row for row in db.recruitment_bookings.find({"org_id": company["_id"], "demo_seed": DEMO_SEED}, session=session)
                          if row.get("interviewer_id") == expert_id and row.get("status") not in {"invited", "awaiting_assignment", "declined", "cancelled"}]
            count = max(5, len(linked) + 2)
            terms = {"opening_id": job["_id"], "opening_title": job["title"], "domain": job["domain"],
                     "planned_interviews": count, "fee_per_interview_minor": 100000,
                     "total_fee_minor": count * 100000, "currency": "INR", "currency_decimals": 2,
                     "evaluation_criteria": deepcopy(job["criteria"]), "evaluation_instructions": job["instructions"]}
            posting = {"_id": allocation_id, **deepcopy(terms), "title": "Backend interviews · allocated batch",
                       "title_key": "backend interviews · allocated batch", "expertise": [job["domain"]],
                       "min_experience_years": 2, "description": "Interview our early-career backend candidates using the published Python, SQL and communication rubric. Submit evidence for every rating.",
                       "org_id": company["_id"], "company_name": company["name"], "status": "allocated", "version": 1,
                       "created_at": stamp - timedelta(days=11), "created_by": owner_id, "updated_at": stamp - timedelta(days=10),
                       "allocated_interviewer_id": expert_id, "allocated_interviewer_name": profile["name"],
                       "allocated_application_id": app_id, "allocated_at": stamp - timedelta(days=10), "allocated_by": owner_id,
                       "booked_interviews": len(linked), "allocation_snapshot": deepcopy(terms),
                       "demo_seed": DEMO_SEED, "demo_allocation_version": ALLOCATION_EXAMPLES_VERSION}
            application = {"_id": app_id, "opportunity_id": allocation_id, "org_id": company["_id"],
                           "company_name": company["name"], "opportunity_title": posting["title"], "interviewer_id": expert_id,
                           "professional": {field: profile.get(field) for field in ("name", "headline", "experience_years", "expertise", "professional_url")},
                           "note": "I can assess Python APIs and SQL and will use the published rubric with specific examples for every score.",
                           "conflict_clear": True, "consented_at": stamp - timedelta(days=11), "accept_terms": True,
                           "terms_accepted_at": stamp - timedelta(days=11), "opportunity_version": 0,
                           "terms_snapshot": deepcopy(terms), "status": "accepted", "version": 1,
                           "allocated_at": stamp - timedelta(days=10),
                           "created_at": stamp - timedelta(days=11), "updated_at": stamp - timedelta(days=10),
                           "allocation_snapshot": deepcopy(terms), "demo_seed": DEMO_SEED,
                           "demo_allocation_version": ALLOCATION_EXAMPLES_VERSION}
            for collection, row in (("recruitment_interviewer_opportunities", posting), ("recruitment_interviewer_applications", application)):
                existing = db[collection].find_one({"_id": row["_id"]}, session=session)
                if existing:
                    raise ValueError("An allocation example ID already exists; no existing award was overwritten.")
            # Upgrade only the exact untouched original open sample. An existing
            # application or any changed field keeps the old posting intact.
            open_id = (current.get("workflow_examples") or {}).get("interviewer_opportunity_id")
            open_posting = db.recruitment_interviewer_opportunities.find_one({"_id": open_id}, session=session) if open_id else None
            can_update_open = (open_posting and open_posting.get("demo_seed") == DEMO_SEED
                               and open_posting.get("demo_workflow_version") == 1
                               and open_posting.get("version") == 0 and open_posting.get("status") == "open"
                               and open_posting.get("title") == "Backend technical interviewer"
                               and open_posting.get("description") == "Conduct 30-minute Python and SQL interviews for early-career candidates. Use the agreed rubric and provide clear evidence and practical feedback."
                               and open_posting.get("min_experience_years") == 2
                               and open_posting.get("expertise") == [job["domain"]]
                               and open_posting.get("planned_interviews") == 5
                               and open_posting.get("created_by") == owner_id
                               and open_posting.get("opening_id") == job["_id"]
                               and not db.recruitment_interviewer_applications.find_one({"opportunity_id": open_id}, session=session))
            if can_update_open and not open_posting.get("fee_per_interview_minor"):
                refreshed = {**open_posting, "fee_per_interview_minor": 100000, "currency": "INR", "currency_decimals": 2,
                             "total_fee_minor": open_posting["planned_interviews"] * 100000,
                             "evaluation_criteria": deepcopy(job["criteria"]), "evaluation_instructions": job["instructions"]}
                db.recruitment_interviewer_opportunities.replace_one({"_id": open_id, "version": 0}, refreshed, session=session)
            db.recruitment_interviewer_opportunities.insert_one(posting, session=session)
            db.recruitment_interviewer_applications.insert_one(application, session=session)
            for row in linked:
                row.update(allocation_id=allocation_id, allocation_reserved=True, allocation_snapshot=deepcopy(terms))
                db.recruitment_bookings.replace_one({"_id": row["_id"], "demo_seed": DEMO_SEED}, row, session=session)
            updated = deepcopy(current)
            updated["allocation_examples_version"] = ALLOCATION_EXAMPLES_VERSION
            updated["workflow_examples"]["allocated_opportunity_id"] = allocation_id
            updated["workflow_examples"]["accepted_application_id"] = app_id
            db.demo_seed_manifests.replace_one({"_id": DEMO_SEED}, updated, session=session)
            return updated
