"""Use awarded interviewer work to authorize and bound candidate scheduling."""
from copy import deepcopy

from fastapi import HTTPException

from app.recruitment.core import get_record, now


def booking_allocation(db, booking, allocation_id, session=None):
    allocation = get_record(db, "recruitment_interviewer_opportunities", allocation_id, session)
    if allocation.get("org_id") != booking["org_id"] or allocation.get("opening_id") != booking["job_id"]:
        raise HTTPException(404, "Work allocation not found for this company and hiring role.")
    terms = allocation.get("allocation_snapshot") or {}
    interviewer_id = allocation.get("allocated_interviewer_id")
    application = db.recruitment_interviewer_applications.find_one({
        "_id": allocation.get("allocated_application_id"), "opportunity_id": allocation_id,
        "interviewer_id": interviewer_id, "status": "accepted",
    }, session=session)
    if (allocation.get("status") != "allocated" or not application or not interviewer_id
            or not terms.get("evaluation_criteria") or not terms.get("fee_per_interview_minor")
            or terms.get("opening_id") != booking["job_id"]):
        raise HTTPException(409, "Accept an interviewer application with complete work terms before booking students.")
    already_reserved = booking.get("allocation_id") == allocation_id and booking.get("allocation_reserved") is True
    if not already_reserved and allocation.get("booked_interviews", 0) >= terms.get("planned_interviews", 0):
        raise HTTPException(409, "This accepted batch is full. Publish another batch for additional interviews.")
    return allocation


def release_reservation(db, booking, session):
    if not booking.get("allocation_id") or not booking.get("allocation_reserved"):
        return
    changed = db.recruitment_interviewer_opportunities.update_one({
        "_id": booking["allocation_id"], "booked_interviews": {"$gt": 0},
    }, {"$inc": {"booked_interviews": -1}, "$set": {"updated_at": now()}}, session=session)
    if changed.modified_count != 1:
        raise HTTPException(409, "The batch reservation changed. Refresh before retrying.")
    booking["allocation_reserved"] = False


def reserve_allocation(db, booking, allocation, session):
    if booking.get("allocation_id") == allocation["_id"] and booking.get("allocation_reserved"):
        return
    release_reservation(db, booking, session)
    terms = allocation["allocation_snapshot"]
    changed = db.recruitment_interviewer_opportunities.update_one({
        "_id": allocation["_id"], "status": "allocated",
        "booked_interviews": {"$lt": terms["planned_interviews"]},
    }, {"$inc": {"booked_interviews": 1}, "$set": {"updated_at": now()}}, session=session)
    if changed.modified_count != 1:
        raise HTTPException(409, "This accepted batch is full or changed. Refresh before booking.")
    booking.update(allocation_id=allocation["_id"], allocation_reserved=True,
                   allocation_snapshot=deepcopy(terms))
    booking["job_snapshot"]["criteria"] = deepcopy(terms["evaluation_criteria"])
    booking["job_snapshot"]["instructions"] = terms["evaluation_instructions"]
