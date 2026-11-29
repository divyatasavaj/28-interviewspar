"""Bounded, scoped recruitment searches. Filtering always precedes pagination."""
import re

from app.recruitment.core import now


BOOKING_STATUSES = ("invited", "awaiting_assignment", "offered", "declined", "scheduled",
                    "in_progress", "correction_requested", "evaluated", "reviewed", "cancelled", "no_show")


def booking_query(scope, status="all", q=""):
    clauses = [scope]
    if status != "all":
        clauses.append({"status": status})
    if q.strip():
        # Escape user input: searches are literal text, never executable regular expressions.
        pattern = {"$regex": re.escape(q.strip()), "$options": "i"}
        clauses.append({"$or": [{field: pattern} for field in (
            "candidate_name", "org_name", "job_snapshot.title", "round_label")]})
    return {"$and": clauses} if len(clauses) > 1 else scope


def booking_page(db, query, user, offset=0, limit=25, sort="upcoming"):
    from app.recruitment.core import booking_view
    total = db.recruitment_bookings.count_documents(query)
    pipeline = [{"$match": query}]
    if sort == "upcoming":
        active = {"$in": ["$status", ["invited", "awaiting_assignment", "offered", "declined", "scheduled", "in_progress", "correction_requested"]]}
        upcoming = {"$and": [{"$in": ["$status", ["offered", "scheduled", "in_progress"]]},
                             {"$gte": ["$start", now()]}]}
        pipeline.extend([
            {"$addFields": {
                "_list_group": {"$cond": [upcoming, 0, {"$cond": [active, 1, 2]}]},
                "_list_time": {"$cond": [upcoming, {"$toLong": "$start"},
                    {"$multiply": [-1, {"$toLong": "$created_at"}]}]},
            }},
            {"$sort": {"_list_group": 1, "_list_time": 1, "_id": 1}},
        ])
    else:
        pipeline.append({"$sort": {"created_at": -1, "_id": -1}})
    pipeline.extend([{"$skip": offset}, {"$limit": limit}, {"$project": {"_list_group": 0, "_list_time": 0}}])
    items = [booking_view(db, row, user) for row in db.recruitment_bookings.aggregate(pipeline)]
    return {"items": items, "total": total, "offset": offset, "limit": limit,
            "has_more": offset + len(items) < total}
