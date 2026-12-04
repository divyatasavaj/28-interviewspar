"""Versioned quotations and explicitly simulated, append-only financial events."""
from fastapi import APIRouter, Depends, HTTPException

from app.recruitment import schemas as schema
from app.recruitment.core import (
    audit, booking_view, gate_resources, get_record, identifier, key, now,
    require_admin, require_booking_staff, role_for_booking, save_booking, transact, user_id,
)
from app.routes.auth import require_user
from app.routes.recruitment import page, recruitment_db

router = APIRouter(prefix="/recruitment", tags=["recruitment test finance"])


def rate(amount, basis_points):
    return (amount * (basis_points or 0) + 5000) // 10000


def calculate(policy):
    base = policy["base_fee_minor"]
    company_fee = (rate(base, policy["company_fee_value"]) if policy["company_fee_type"] == "bps"
                   else policy["company_fee_value"])
    commission = (rate(base, policy["commission_value"]) if policy["commission_type"] == "bps"
                  else policy["commission_value"])
    company_tax_basis = company_fee if policy["company_tax_basis"] == "company_fee" else base + company_fee
    company_tax = rate(company_tax_basis, policy.get("company_tax_bps"))
    worker_tax = rate(commission, policy.get("interviewer_tax_bps"))
    withholding = rate(base, policy.get("withholding_bps"))
    net = base - commission - worker_tax - withholding
    if net < 0:
        raise HTTPException(422, "The configured deductions exceed interviewer compensation.")
    return {"base_fee_minor": base, "company_fee_minor": company_fee, "commission_minor": commission,
            "company_tax_minor": company_tax, "interviewer_tax_minor": worker_tax,
            "withholding_minor": withholding, "interviewer_net_minor": net,
            "company_total_minor": base + company_fee + company_tax}


@router.post("/pricing", status_code=201)
def create_pricing(body: schema.Pricing, db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    value = body.model_dump()
    calculate(value)
    def create(session):
        row = {"_id": identifier(), **value, "created_at": now(), "created_by": user_id(user), "active": True}
        db.recruitment_pricing.insert_one(row, session=session)
        audit(db, user, "test_pricing_created", row["_id"], details={"currency": row["currency"]}, session=session)
        return row
    return transact(db, create)


@router.post("/bookings/{booking_id}/quote", status_code=201)
def create_quote(booking_id: str, body: schema.Quote, db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    def create(session):
        gate_resources(db, ["booking:" + booking_id], session)
        booking = get_record(db, "recruitment_bookings", booking_id, session)
        if booking["status"] not in {"offered", "declined"} or booking["finance"]["collection_status"] not in {"pending", "test_failed"}:
            raise HTTPException(409, "A quotation requires an offered assignment with no collected test charge.")
        policy = get_record(db, "recruitment_pricing", body.policy_id, session)
        if not policy.get("active") or policy["mode"] != "test":
            raise HTTPException(409, "Choose an active test pricing policy.")
        policy = dict(policy)
        allocation = booking.get("allocation_snapshot")
        if booking.get("allocation_id"):
            if not allocation or (policy["currency"], policy["currency_decimals"]) != (allocation["currency"], allocation["currency_decimals"]):
                raise HTTPException(409, "Choose a pricing policy in the accepted batch's currency.")
            policy["base_fee_minor"] = allocation["fee_per_interview_minor"]
        org = get_record(db, "recruitment_organizations", booking["org_id"], session)
        row = {
            "_id": identifier(), "booking_id": booking_id, "policy_id": policy["_id"],
            "mode": "test", "currency": policy["currency"], "currency_decimals": policy["currency_decimals"],
            **calculate(policy), "policy_snapshot": policy, "tax_notes": policy["tax_notes"],
            "service_code": policy["service_code"], "created_at": now(), "created_by": user_id(user),
            "customer_snapshot": {field: org.get(field, "") for field in ("name", "legal_name", "address", "gstin", "state_code")},
            "service_description": booking["job_snapshot"]["title"] + " · " + booking["round_label"],
            "interviewer_id": booking["interviewer_id"], "approved_at": None,
            "allocation_id": booking.get("allocation_id"),
        }
        db.recruitment_quotes.insert_one(row, session=session)
        booking["quote_id"] = row["_id"]
        save_booking(db, booking, body.version, session)
        audit(db, user, "test_quote_created", row["_id"], booking["org_id"], {"booking_id": booking_id}, session)
        return booking_view(db, booking, user, session)
    return transact(db, create)


@router.post("/bookings/{booking_id}/quote/approve")
def approve_quote(booking_id: str, body: schema.QuoteApproval, db=Depends(recruitment_db), user=Depends(require_user)):
    def approve(session):
        gate_resources(db, ["booking:" + booking_id], session)
        booking = get_record(db, "recruitment_bookings", booking_id, session)
        require_booking_staff(db, booking, user, owner=True, session=session)
        if booking["status"] != "offered" or not booking.get("quote_id"):
            raise HTTPException(409, "An offered interview with a quotation is required.")
        quote = get_record(db, "recruitment_quotes", booking["quote_id"], session)
        db.recruitment_quotes.update_one({"_id": quote["_id"]}, {
            "$set": {"approved_at": now(), "approved_by": user_id(user)},
        }, session=session)
        save_booking(db, booking, body.version, session)
        audit(db, user, "test_quote_approved", quote["_id"], booking["org_id"],
              {"booking_id": booking_id}, session=session)
        return booking_view(db, booking, user, session)
    return transact(db, approve)


@router.post("/bookings/{booking_id}/finance-events", status_code=201)
def financial_event(booking_id: str, body: schema.FinancialEvent, db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    def record(session):
        gate_resources(db, ["booking:" + booking_id], session)
        booking = get_record(db, "recruitment_bookings", booking_id, session)
        quote = get_record(db, "recruitment_quotes", booking.get("quote_id"), session)
        if quote["mode"] != "test" or not quote.get("approved_at"):
            raise HTTPException(409, "Only approved test quotations can be settled.")
        event_id = key("test-finance", body.idempotency_key)
        existing = db.recruitment_ledger.find_one({"_id": event_id}, session=session)
        signature = {"booking_id": booking_id, **body.model_dump()}
        if existing:
            if existing["request"] != signature:
                raise HTTPException(409, "This idempotency key belongs to a different financial action.")
            return {"event": existing, "interview": booking_view(db, booking, user, session), "replayed": True}
        finance = booking["finance"]
        operation = body.action
        amount = 0
        if operation in {"collect", "collection_failed"}:
            if finance["collection_status"] not in {"pending", "test_failed"}:
                raise HTTPException(409, "This quotation already has a collected test charge.")
            if booking["status"] not in {"offered", "scheduled", "in_progress", "evaluated", "reviewed", "correction_requested"}:
                raise HTTPException(409, "This interview cannot collect a test payment.")
            finance["collection_status"] = "test_paid" if operation == "collect" else "test_failed"
            if operation == "collect":
                amount = quote["company_total_minor"]
                finance["collected_minor"] = amount
        elif operation == "refund":
            if finance["payout_status"] == "test_paid":
                raise HTTPException(409, "Payout recovery policy is needed before refunding a settled interview.")
            available = finance["collected_minor"] - finance["refunded_minor"]
            amount = body.amount_minor or available
            if amount <= 0 or amount > available:
                raise HTTPException(409, "Refund must be within the remaining collected test amount.")
            finance["refunded_minor"] += amount
            finance["collection_status"] = ("test_refunded" if finance["refunded_minor"] == finance["collected_minor"]
                                            else "partially_refunded")
        else:
            if booking["status"] != "reviewed":
                raise HTTPException(409, "Company review is needed before settling interview earnings.")
            if db.recruitment_cases.find_one({"booking_id": booking_id, "kind": {"$in": ["dispute", "refund_request"]},
                                              "status": "open"}, session=session):
                raise HTTPException(409, "Resolve the open dispute or refund request before payout.")
            if finance["collection_status"] != "test_paid" or finance["refunded_minor"]:
                raise HTTPException(409, "The full test company payment must be available before payout.")
            if finance["payout_status"] == "test_paid":
                raise HTTPException(409, "These interview earnings have already been settled.")
            if quote["interviewer_id"] != booking["interviewer_id"]:
                raise HTTPException(409, "The quotation belongs to a different interviewer.")
            finance["payout_status"] = "test_paid" if operation == "payout" else "test_failed"
            if operation == "payout":
                amount = quote["interviewer_net_minor"]
                finance["paid_out_minor"] = amount
        if operation != "refund" and body.amount_minor is not None:
            raise HTTPException(422, "Amounts for this action come from the approved quotation.")
        entry = {
            "_id": event_id, "booking_id": booking_id, "org_id": booking["org_id"], "quote_id": quote["_id"],
            "interviewer_id": booking["interviewer_id"], "mode": "test", "action": operation,
            "amount_minor": amount, "currency": quote["currency"], "currency_decimals": quote["currency_decimals"],
            "created_at": now(), "actor_id": user_id(user), "note": body.note, "request": signature,
        }
        db.recruitment_ledger.insert_one(entry, session=session)
        save_booking(db, booking, booking["version"], session)
        audit(db, user, "test_" + operation, entry["_id"], booking["org_id"],
              {"booking_id": booking_id, "amount_minor": amount}, session)
        return {"event": entry, "interview": booking_view(db, booking, user, session), "replayed": False}
    return transact(db, record)


@router.get("/bookings/{booking_id}/statement")
def statement(booking_id: str, db=Depends(recruitment_db), user=Depends(require_user)):
    booking = get_record(db, "recruitment_bookings", booking_id)
    role = role_for_booking(db, booking, user)
    if role not in {"owner", "recruiter", "interviewer", "admin"} or not booking.get("quote_id"):
        raise HTTPException(404, "Financial statement not found")
    quote = get_record(db, "recruitment_quotes", booking["quote_id"])
    projected = booking_view(db, booking, user)
    events = page(db.recruitment_ledger, {"booking_id": booking_id})
    if role == "interviewer":
        events = [row for row in events if row["action"] in {"payout", "payout_failed"} and row["interviewer_id"] == user_id(user)]
    else:
        events = [row for row in events if role == "admin" or row["action"] in {"collect", "collection_failed", "refund"}]
    policy = quote["policy_snapshot"]
    supplier = {field: policy.get("supplier_" + field, "") for field in ("legal_name", "address", "gstin", "state_code")}
    return {
        "document_type": "test_statement", "mode": "test", "valid_tax_invoice": False,
        "audience": projected["quote"]["audience"],
        "statement_number": "TEST-" + quote["_id"][:16], "issued_at": quote["created_at"],
        "service_description": quote["service_description"], "service_code": quote["service_code"],
        "supplier": supplier, "customer": quote["customer_snapshot"] if role != "interviewer" else {"name": booking["org_name"]},
        "place_of_supply_state": quote["customer_snapshot"].get("state_code", ""),
        "reverse_charge": policy["reverse_charge"], "tax_applicability_reviewed": policy["tax_applicability_reviewed"],
        "quote": projected["quote"], "finance": projected["finance"],
        "events": [{field: row[field] for field in ("_id", "action", "mode", "amount_minor", "currency", "currency_decimals", "created_at")} for row in events],
        "notice": "Test financial record. No money has moved. This document is not a valid GST tax invoice.",
    }


@router.post("/cases", status_code=201)
def create_case(body: schema.Case, db=Depends(recruitment_db), user=Depends(require_user)):
    def create(session):
        gate_resources(db, ["booking:" + body.booking_id], session)
        booking = get_record(db, "recruitment_bookings", body.booking_id, session)
        role = role_for_booking(db, booking, user, session)
        if role not in {"owner", "recruiter", "admin", "candidate", "interviewer"}:
            raise HTTPException(403, "You cannot raise a case for this interview.")
        row = {"_id": identifier(), **body.model_dump(), "org_id": booking["org_id"],
               "created_by": user_id(user), "status": "open", "version": 0, "created_at": now()}
        db.recruitment_cases.insert_one(row, session=session)
        save_booking(db, booking, booking["version"], session)
        audit(db, user, "case_opened", row["_id"], booking["org_id"], {"kind": body.kind}, session)
        return row
    return transact(db, create)


@router.get("/cases")
def cases(db=Depends(recruitment_db), user=Depends(require_user)):
    return {"items": page(db.recruitment_cases, {} if user.get("recruitment_admin") else {"created_by": user_id(user)})}


@router.post("/cases/{case_id}/resolve")
def resolve_case(case_id: str, body: schema.Resolution, db=Depends(recruitment_db), user=Depends(require_user)):
    require_admin(user)
    def resolve(session):
        case = get_record(db, "recruitment_cases", case_id, session)
        gate_resources(db, ["booking:" + case["booking_id"]], session)
        if case["status"] != "open" or case["version"] != body.version:
            raise HTTPException(409, "This case has already changed.")
        db.recruitment_cases.update_one({"_id": case_id, "version": body.version}, {"$set": {
            "status": body.status, "resolution": body.note, "resolved_at": now(), "resolved_by": user_id(user),
        }, "$inc": {"version": 1}}, session=session)
        audit(db, user, "case_" + body.status, case_id, case["org_id"], session=session)
        return {"message": "Case resolution saved."}
    return transact(db, resolve)
