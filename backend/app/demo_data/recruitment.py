"""Synthetic recruitment scenarios for the guarded, persistent demo database.

No providers are called. Quotes, decisions, verification and evaluations are
illustrative fixtures, not real commercial or hiring evidence.
"""
from collections import defaultdict
from copy import deepcopy
from datetime import timedelta

from app.recruitment.core import key
from app.recruitment.schemas import Evaluation, Opening, Organization, Pricing, Professional

DEMO_SEED = "interviewspar_demo_v1"


def demo_id(name):
    return key(DEMO_SEED, "recruitment", name)


def seed_recruitment(db, users, now):
    """Insert once after the launcher verifies the reserved demo database."""
    if now.tzinfo is None:
        raise ValueError("Demo dates must be timezone-aware")
    for role in ("company", "college", "admin", "interviewer", "candidate", "student", "teammate", "expert_pending"):
        if role not in users:
            raise ValueError("Missing demo account: " + role)
    from app.recruitment.finance import calculate
    rows = defaultdict(list)
    uid = lambda role: str(users[role]["_id"])

    def add(collection, name, values, record_id=None):
        row = {"_id": record_id or demo_id(name), **deepcopy(values), "demo_seed": DEMO_SEED}
        rows[collection].append(row)
        return row

    company = add("recruitment_organizations", "company", {
        **Organization(name="DEMO Aster Hiring", kind="company", website="https://example.com/demo-company",
            legal_name="DEMO Aster Company — fictional", address="DEMO address, Ahmedabad, India", state_code="24").model_dump(),
        "verification": "approved", "verification_note": "DEMO fixture approval; no real business was verified.",
        "version": 0, "created_at": now - timedelta(days=30),
    })
    college = add("recruitment_organizations", "college", {
        **Organization(name="DEMO Horizon College", kind="college", website="https://example.com/demo-college",
            legal_name="DEMO Horizon College — fictional", address="DEMO campus address, Gujarat, India", state_code="24").model_dump(),
        "verification": "approved", "verification_note": "DEMO fixture approval; no real college was verified.",
        "version": 0, "created_at": now - timedelta(days=30),
    })
    for organization, role, access in [(company, "company", "owner"), (company, "teammate", "viewer"), (college, "college", "owner")]:
        add("recruitment_memberships", "membership-" + role, {
            "org_id": organization["_id"], "user_id": uid(role), "name": users[role]["name"],
            "email": users[role]["email"], "role": access, "active": True, "created_at": now - timedelta(days=25),
        }, key(organization["_id"], uid(role)))

    criteria = [{"id": "reasoning", "label": "Technical reasoning", "max_score": 5,
                 "guidance": "Use a concrete example and explain tradeoffs and edge cases."},
                {"id": "communication", "label": "Clear communication", "max_score": 5,
                 "guidance": "Explain the approach in a structured way and clarify assumptions."}]
    openings = []
    for slug, title, domain, skills in [
        ("backend", "DEMO Backend Engineer", "Backend", ["APIs", "SQL", "Testing"]),
        ("frontend", "DEMO Frontend Developer", "Frontend", ["React", "Accessibility", "JavaScript"]),
        ("qa", "DEMO QA Engineer", "QA", ["Test design", "Automation", "Debugging"]),
    ]:
        opening = Opening(title=title, domain=domain, experience="Student / early career",
            skills=skills, description="DEMO role: explain practical decisions, test an example, and discuss reliable delivery.",
            instructions="DEMO interview. Meeting URLs are placeholders; no real video call is scheduled.",
            criteria=criteria, partner_college_ids=[college["_id"]]).model_dump()
        openings.append(add("recruitment_openings", "opening-" + slug, {
            **opening, "org_id": company["_id"], "status": "open", "version": 0,
            "created_at": now - timedelta(days=20), "created_by": uid("company"),
        }))
    job = openings[0]
    template_opening = {field: deepcopy(job[field]) for field in (
        "title", "domain", "experience", "skills", "description", "instructions", "criteria")}
    template_opening["partner_college_ids"] = []
    add("recruitment_templates", "template-backend", {"org_id": company["_id"],
        "name": "DEMO Early-career backend rubric", "name_key": "demo early-career backend rubric",
        "opening": template_opening, "created_by": uid("company"), "created_at": now - timedelta(days=10)})

    base = (now + timedelta(days=2)).replace(hour=9, minute=0, second=0, microsecond=0)
    windows = [{"start": now - timedelta(hours=1), "end": now + timedelta(hours=2)},
               *[{"start": base + timedelta(days=day), "end": base + timedelta(days=day, hours=8)} for day in range(7)]]
    for role, status, headline in [("interviewer", "approved", "DEMO Verified technical interviewer"),
                                    ("expert_pending", "pending", "DEMO Interviewer awaiting verification")]:
        profile = Professional(headline=headline, experience_years=6 if status == "approved" else 3,
            expertise=["Backend", "Frontend", "QA"], professional_url="https://example.com/demo-professional",
            evidence="DEMO synthetic professional history and interviewing examples. No real employment or identity was checked.",
            availability=windows).model_dump()
        add("recruitment_professionals", "professional-" + role, {
            **profile, "name": users[role]["name"], "email": users[role]["email"], "status": status,
            "created_at": now - timedelta(days=14),
            **({"verified_at": now - timedelta(days=12), "verified_by": uid("admin"),
                "verification_note": "DEMO approval for a synthetic account only."} if status == "approved" else {}),
        }, uid(role))

    student = add("recruitment_students", "college-student", {"org_id": college["_id"],
        "user_id": uid("student"), "name": users["student"]["name"], "email": users["student"]["email"],
        "status": "accepted", "screening": "passed", "screening_note": "DEMO initial screening passed using synthetic answers.",
        "share_with_employers": True, "consent_at": now - timedelta(days=14),
        "accepted_at": now - timedelta(days=14), "version": 1, "created_at": now - timedelta(days=15)})

    policy = add("recruitment_pricing", "pricing", {
        **Pricing(name="DEMO INR illustration — not platform pricing", base_fee_minor=100000,
            company_fee_type="fixed", company_fee_value=10000, commission_type="bps", commission_value=1000,
            company_tax_basis="company_fee", tax_notes="DEMO illustrative amounts only. Tax applicability has not been determined.",
            service_code="DEMO-ONLY", supplier_legal_name="DEMO fictional platform", supplier_address="DEMO address, India",
            mode="test").model_dump(), "active": True, "created_by": uid("admin"), "created_at": now - timedelta(days=15),
    })
    amounts = calculate(policy)
    snapshot = {field: deepcopy(job[field]) for field in (
        "title", "domain", "experience", "skills", "description", "instructions", "criteria")}

    def invite(kind, recipient, name, **target):
        organization = college if kind == "college" else company
        return add("recruitment_invitations", name, {"kind": kind, "org_id": organization["_id"],
            "org_name": organization["name"], "email": users[recipient]["email"],
            "token_hash": key("demo-only-invitation", name), "status": "pending", "created_at": now,
            "expires_at": now + timedelta(days=7), **target})

    def booking(name, status, person="candidate", start=None, referred=False):
        created = now - timedelta(days=16)
        row = add("recruitment_bookings", "booking-" + name, {"org_id": company["_id"], "org_name": company["name"],
            "job_id": job["_id"], "job_snapshot": snapshot, "candidate_email": users[person]["email"],
            "candidate_name": users[person]["name"], "candidate_user_id": None if status == "invited" else uid(person),
            "round_label": "DEMO " + name.replace("-", " "), "round_key": "demo " + name.replace("-", " "),
            "status": status, "version": 1, "availability": [] if status == "invited" else windows,
            "decision": "pending", "created_at": created, "updated_at": now,
            "college_id": college["_id"] if referred else None, "college_consent": referred,
            "finance": {"collection_status": "pending", "collected_minor": 0, "refunded_minor": 0,
                        "payout_status": "not_earned", "paid_out_minor": 0}})
        if status != "invited":
            row.update(consent_at=now - timedelta(days=15), consent_version="recruitment-v1")
        if start is not None:
            row.update(start=start, end=start + timedelta(minutes=30), interviewer_id=uid("interviewer"),
                       interviewer_name=users["interviewer"]["name"], meeting_url="https://example.com/demo-interview-room")
        if status not in {"invited", "awaiting_assignment", "offered"}:
            accepted = min(now - timedelta(hours=1), (start or now) - timedelta(days=1))
            row.update(accepted_at=accepted, conflict_attested_at=accepted)
        if status in {"in_progress", "correction_requested", "reviewed"}:
            row.update(candidate_joined_at=start, interviewer_joined_at=start + timedelta(minutes=1))
        return row

    def quote(row, approved=True):
        created = min(now - timedelta(days=1), row.get("start", now) - timedelta(days=1))
        result = add("recruitment_quotes", "quote-" + row["_id"], {"booking_id": row["_id"], "policy_id": policy["_id"],
            "mode": "test", "currency": policy["currency"], "currency_decimals": policy["currency_decimals"],
            **amounts, "policy_snapshot": policy, "tax_notes": policy["tax_notes"], "service_code": policy["service_code"],
            "created_at": created, "created_by": uid("admin"),
            "customer_snapshot": {field: company.get(field, "") for field in ("name", "legal_name", "address", "gstin", "state_code")},
            "service_description": job["title"] + " · " + row["round_label"], "interviewer_id": uid("interviewer"),
            "approved_at": created + timedelta(hours=1) if approved else None,
            **({"approved_by": uid("company")} if approved else {})})
        row["quote_id"] = result["_id"]
        if approved and row.get("accepted_at"):
            row["accepted_at"] = max(row["accepted_at"], result["approved_at"] + timedelta(minutes=1))
            row["conflict_attested_at"] = row["accepted_at"]
        return result

    def evaluate(row, release=False, decision="hold", share_college=False):
        submitted = row["end"] + timedelta(hours=1)
        evaluation = Evaluation(version=row["version"], ratings=[
            {"criterion_id": "reasoning", "score": 4, "evidence": "DEMO answer explained idempotency with an example and an edge case."},
            {"criterion_id": "communication", "score": 4, "evidence": "DEMO answer stated assumptions and compared two practical alternatives."}],
            strengths="DEMO feedback: clear structure and practical examples supported the answer.",
            improvements="DEMO feedback: explain failure recovery and test the boundary conditions.",
            recommendation="advance", internal_notes="DEMO PRIVATE company note — must never appear in candidate or college feedback.").model_dump(exclude={"version"})
        evaluation.update(revision=1, submitted_at=submitted, interviewer_id=uid("interviewer"))
        row.update(evaluation=evaluation, evaluation_history=[], reviewed_at=submitted + timedelta(hours=1),
                   decision=decision, decision_at=submitted + timedelta(hours=2), decision_revision=1,
                   decision_note="DEMO company decision based on synthetic evidence.")
        row["finance"]["payout_status"] = "pending_review"
        if release:
            public = deepcopy(evaluation)
            public.pop("internal_notes", None)
            row.update(released_evaluation=public, released_at=submitted + timedelta(hours=3),
                       released_decision=decision, released_decision_revision=1, release_to_college=share_college)

    def ledger(row, quotation, action, amount):
        request_key = "demo-" + row["_id"][:16] + "-" + action
        note = "DEMO simulated " + action + "; no money moved."
        signature = {"booking_id": row["_id"], "idempotency_key": request_key, "action": action,
                     "amount_minor": amount if action == "refund" else None, "note": note, "mode": "test"}
        return add("recruitment_ledger", "ledger-" + request_key, {"booking_id": row["_id"], "org_id": company["_id"],
            "quote_id": quotation["_id"], "interviewer_id": uid("interviewer"), "mode": "test", "action": action,
            "amount_minor": amount, "currency": "INR", "currency_decimals": 2,
            "created_at": now - timedelta(days=1) + timedelta(minutes=0 if action == "collect" else 1),
            "actor_id": uid("admin"), "note": note, "request": signature},
            key("test-finance", request_key))

    pending = booking("invitation-to-accept", "invited", person="student", referred=True)
    invite("candidate", "student", "candidate-invitation", booking_id=pending["_id"])
    awaiting = booking("share-and-book", "awaiting_assignment")
    offered = booking("offer-to-accept", "offered", start=base + timedelta(days=1, hours=2))
    quote(offered)
    scheduled = booking("upcoming-confirmed", "scheduled", start=base + timedelta(hours=2))
    quote(scheduled)
    live = booking("attendance-and-evaluation", "in_progress", start=now - timedelta(minutes=10))
    quote(live)
    correction = booking("correction-requested", "correction_requested", start=now - timedelta(days=5))
    quote(correction)
    evaluate(correction)
    correction.update(decision="pending", decision_at=None, decision_revision=None, reviewed_at=None,
                      correction_note="DEMO correction: add specific edge-case evidence before the company reviews again.")
    released = booking("released-and-paid", "reviewed", start=now - timedelta(days=8))
    released_quote = quote(released)
    evaluate(released, release=True, decision="shortlist")
    private = booking("private-company-review", "reviewed", start=now - timedelta(days=6))
    private_quote = quote(private)
    evaluate(private)
    disputed = booking("college-feedback-and-dispute", "reviewed", person="student", referred=True, start=now - timedelta(days=4))
    disputed_quote = quote(disputed)
    evaluate(disputed, release=True, decision="hold", share_college=True)
    cancelled = booking("cancelled-and-refunded", "cancelled", start=now - timedelta(days=2))
    cancelled_quote = quote(cancelled)
    cancelled["cancellation_note"] = "DEMO cancellation so refund records and calendar cancellation can be inspected."
    for row, quotation in [(released, released_quote), (private, private_quote), (disputed, disputed_quote), (cancelled, cancelled_quote)]:
        row["finance"].update(collection_status="test_paid", collected_minor=quotation["company_total_minor"])
        ledger(row, quotation, "collect", quotation["company_total_minor"])
    released["finance"].update(payout_status="test_paid", paid_out_minor=released_quote["interviewer_net_minor"])
    ledger(released, released_quote, "payout", released_quote["interviewer_net_minor"])
    cancelled["finance"].update(collection_status="test_refunded", refunded_minor=cancelled_quote["company_total_minor"])
    ledger(cancelled, cancelled_quote, "refund", cancelled_quote["company_total_minor"])
    add("recruitment_cases", "open-dispute", {"booking_id": disputed["_id"], "org_id": company["_id"],
        "kind": "dispute", "message": "DEMO dispute: review the interviewer evidence before attempting a simulated payout.",
        "created_by": uid("student"), "status": "open", "version": 0, "created_at": now - timedelta(hours=2)})
    add("recruitment_cases", "resolved-complaint", {"booking_id": released["_id"], "org_id": company["_id"],
        "kind": "complaint", "message": "DEMO request to clarify the shared feedback wording.",
        "created_by": uid("candidate"), "status": "resolved", "version": 1, "created_at": now - timedelta(days=2),
        "resolution": "DEMO resolution: the fictional company clarified the example.", "resolved_at": now - timedelta(days=1)})
    add("recruitment_quality_reviews", "quality-review", {"booking_id": released["_id"], "org_id": company["_id"],
        "interviewer_id": uid("interviewer"), "interviewer_name": users["interviewer"]["name"],
        "reviewer_id": uid("company"), "evaluation_revision": 1, "evidence_quality": 4, "job_relevance": 5,
        "professionalism": 4, "note": "DEMO quality review: the fictional interviewer supplied clear job-related evidence.",
        "created_at": now - timedelta(days=7)}, key(released["_id"], "1"))

    for person, row, audience, title in [
        ("candidate", scheduled, "candidate", "DEMO interview confirmed"),
        ("candidate", released, "candidate", "DEMO released feedback available"),
        ("interviewer", offered, "interviewer", "DEMO assignment waiting for acceptance"),
        ("interviewer", correction, "interviewer", "DEMO evaluation correction requested"),
        ("student", disputed, "candidate", "DEMO company feedback shared"),
        ("college", disputed, "college", "DEMO consented placement feedback shared"),
        ("company", private, "staff", "DEMO evaluation ready for company review"),
    ]:
        add("recruitment_notifications", "notification-" + person + row["_id"], {"user_id": uid(person),
            "booking_id": row["_id"], "audience": audience, "event": "demo_seed", "title": title,
            "message": "DEMO update. Open this synthetic interview to inspect its next step and access controls.",
            "created_at": now - timedelta(minutes=30), "read_at": None, "email_state": "suppressed", "attempts": 0})
    for index, row in enumerate(rows["recruitment_bookings"]):
        add("recruitment_audit", "audit-" + row["_id"], {"actor_id": uid("admin"), "event": "demo_scenario_seeded",
            "entity_id": row["_id"], "org_id": company["_id"], "created_at": now - timedelta(minutes=index),
            "details": {"notice": "DEMO synthetic workflow fixture, not a real interview or transaction.", "scenario": row["round_label"]}})

    for collection, documents in rows.items():
        if documents:
            db[collection].insert_many(documents, ordered=True)
    return {"company_id": company["_id"], "college_id": college["_id"],
            "opening_ids": [item["_id"] for item in openings], "college_student_id": student["_id"],
            "booking_ids": {name: row["_id"] for name, row in [
                ("invitation", pending), ("awaiting_assignment", awaiting), ("offered", offered), ("scheduled", scheduled),
                ("in_progress", live), ("correction", correction), ("released", released), ("private", private),
                ("disputed", disputed), ("cancelled", cancelled)]},
            "counts": {collection: len(documents) for collection, documents in rows.items()}}
