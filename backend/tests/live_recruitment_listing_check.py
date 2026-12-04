"""Real MongoDB paging/template acceptance in a disposable LOCAL test database.

Run with MONGODB_URL pointing to a local replica set. No real email or money moves.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient
from pymongo import MongoClient
from bson import ObjectId

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
uri = os.environ["MONGODB_URL"]
assert urlsplit(uri).hostname in {"localhost", "127.0.0.1"}, "Only disposable local testing is supported"
database = "recruitment_listing_check_" + uuid4().hex
os.environ.update({"MONGODB_DATABASE": database, "JWT_SECRET": "local-listing-test-secret-with-enough-entropy",
                   "SMTP_HOST": "", "SMTP_FROM": "", "GROQ_API_KEY": "", "JUDGE0_API_URL": ""})

from main import app
from app.policies import TERMS_VERSION, PRIVACY_VERSION
from app.recruitment.core import key


def run(client, db):
    checks = []

    def check(label, condition):
        assert condition, label
        checks.append(label)
        print("PASS " + label, flush=True)

    def account(name):
        response = client.post("/api/auth/signup", json={"name": name, "email": name + "@example.com",
            "password": "Synthetic-listing-password-783", "accepted_terms": True,
            "terms_version": TERMS_VERSION, "privacy_version": PRIVACY_VERSION})
        assert response.status_code == 201, response.text
        row = db.users.find_one({"email": name + "@example.com"})
        db.users.update_one({"_id": row["_id"]}, {"$set": {"email_verified": True}})
        return {"id": str(row["_id"]), "headers": {"Authorization": "Bearer " + response.json()["access_token"]}}

    def call(method, path, actor=None, body=None, status=200):
        response = client.request(method, "/api/recruitment" + path,
            headers=actor["headers"] if actor else {}, **({"json": body} if body is not None else {}))
        assert response.status_code == status, (method, path, response.status_code, response.text[:500])
        return response.json()

    owner, candidate, expert, outsider, viewer = [account(name) for name in ("listing-owner", "listing-candidate", "listing-expert", "listing-outsider", "listing-viewer")]
    operator = account("listing-operator")
    db.users.update_one({"_id":ObjectId(operator["id"])},{"$set":{"recruitment_admin":True}})
    organization = call("POST", "/organizations", owner, {"name": "Synthetic Listing Company", "kind": "company"}, 201)
    other_organization = call("POST", "/organizations", outsider, {"name": "Other Synthetic Company", "kind": "company"}, 201)
    for company, actor in [(organization, owner), (other_organization, outsider)]:
        call("POST",f"/organizations/{company['_id']}/approval-request",actor,{
            "version":company["version"],"message":"Synthetic organization identity evidence for listing acceptance checks."})
        call("POST",f"/organizations/{company['_id']}/verification",operator,{
            "version":company["version"]+1,"status":"approved","note":"Synthetic platform approval for controlled listing tests."})
    org_id = organization["_id"]
    db.recruitment_memberships.insert_one({"_id": key(org_id, viewer["id"]), "org_id": org_id,
        "user_id": viewer["id"], "role": "viewer", "active": True, "name": "Read only", "email": "listing-viewer@example.com"})
    config = {"title": "Backend Engineer", "domain": "Backend", "experience": "Entry level",
        "skills": ["APIs", "SQL"], "description": "Build reliable APIs and explain database decisions with examples.",
        "instructions": "Explain your reasoning and test edge cases.", "criteria": [
            {"id": "api", "label": "API reasoning", "max_score": 5, "guidance": "Support design choices with a concrete API example."}]}
    job = call("POST", f"/organizations/{org_id}/openings", owner, config, 201)
    invitation = call("POST", f"/openings/{job['_id']}/candidates", owner, {"candidates": [
        {"name": "Synthetic Candidate", "email": "listing-candidate@example.com"}]}, 201)["invitations"][0]
    now = datetime.now(timezone.utc)
    call("POST", f"/invitations/{invitation['id']}/accept", candidate, {"consent": True,
        "availability": [{"start": (now + timedelta(hours=1)).isoformat(), "end": (now + timedelta(hours=5)).isoformat()}]})
    original = db.recruitment_bookings.find_one({"candidate_user_id": candidate["id"]})
    db.recruitment_bookings.delete_one({"_id": original["_id"]})
    rows = []
    for index in range(137):
        row = {**deepcopy(original), "_id": uuid4().hex, "candidate_name": "Synthetic Candidate " + str(index),
               "round_label": "Round " + str(index), "round_key": "round " + str(index), "created_at": now - timedelta(days=137-index),
               "interviewer_id": expert["id"], "interviewer_name": "Synthetic Expert", "status": "reviewed"}
        if index == 0:
            row["candidate_name"] = "Legacy [API].* Candidate"
        if index in {1, 2, 3}:
            row["status"] = "scheduled"
            row["start"] = now + timedelta(hours={1: 2, 2: 1, 3: -2}[index])
            row["end"] = row["start"] + timedelta(minutes=30)
        rows.append(row)
    db.recruitment_bookings.insert_many(rows)
    foreign = {**deepcopy(rows[0]), "_id": uuid4().hex, "org_id": other_organization["_id"],
               "candidate_user_id": outsider["id"], "candidate_email": "listing-outsider@example.com", "interviewer_id": outsider["id"]}
    db.recruitment_bookings.insert_one(foreign)

    admin_ids=[]
    for offset in range(0,138,25):
        result=call("GET", "/admin/bookings?sort=newest&offset="+str(offset),operator)
        assert result["total"]==138
        admin_ids.extend(item["_id"] for item in result["items"])
    check("Administrator can reach all interviews across organizations beyond the first hundred",len(set(admin_ids))==138)
    call("GET", "/admin/bookings",owner,status=403)
    call("GET", "/admin/bookings",viewer,status=403)
    check("Company owners and viewers cannot use the administrator interview listing",True)

    summary=call("GET", "/action-summary",owner)
    release=next(item for item in summary["actions"] if item["label"]=="Reviewed feedback to release")
    from urllib.parse import parse_qs
    destination=parse_qs(release["path"].split("?",1)[1])
    check("Pending feedback links directly to matching company interviews",destination["stage"]==["interviews"] and destination["status"]==["reviewed"] and destination["org"]==[org_id])

    for actor, path, label in [(candidate, "/my-bookings?role=candidate", "candidate"),
                               (expert, "/my-bookings?role=interviewer", "interviewer"),
                               (owner, f"/organizations/{org_id}/bookings?sort=newest", "company")]:
        fetched = []
        for offset in range(0, 137, 25):
            result = call("GET", path + "&offset=" + str(offset), actor)
            assert result["total"] == 137
            assert result["has_more"] == (offset < 125)
            fetched.extend(item["_id"] for item in result["items"])
        check(f"All 137 {label} interviews remain reachable across six pages without duplicates or foreign records",
              len(fetched) == len(set(fetched)) == 137 and foreign["_id"] not in fetched)

    upcoming = call("GET", "/my-bookings?role=candidate", candidate)
    check("Upcoming sorting puts the nearest future appointment before later and past appointments",
          [row["_id"] for row in upcoming["items"][:2]] == [rows[2]["_id"], rows[1]["_id"]])
    status = call("GET", f"/organizations/{org_id}/bookings?status=scheduled", owner)
    check("Progress filtering searches the database before paging, including records older than the first hundred",
          status["total"] == 3 and {row["_id"] for row in status["items"]} == {rows[i]["_id"] for i in (1, 2, 3)})
    literal = call("GET", "/my-bookings?role=candidate&q=%5BAPI%5D.%2A", candidate)
    check("Literal special-character search finds an older interview without regex expansion", literal["total"] == 1 and literal["items"][0]["_id"] == rows[0]["_id"])
    workspace = call("GET", "/workspace", candidate)
    check("Light workspace preview keeps only ten bookings while finding older active interviews", len(workspace["bookings"]) == 10 and workspace["has_active_candidate_bookings"])
    call("GET", f"/organizations/{org_id}/bookings", outsider, status=404)
    check("Another company cannot access the interview list", True)

    call("POST", f"/organizations/{org_id}/templates", viewer, {"name": "Read-only rejected", "opening": config}, 404)
    saved = call("POST", f"/organizations/{org_id}/templates", owner, {"name": "Backend starter", "opening": config}, 201)
    call("POST", f"/organizations/{org_id}/templates", owner, {"name": "BACKEND STARTER", "opening": config}, 409)
    call("POST", f"/organizations/{org_id}/templates", owner, {"name": "Invalid sharing", "opening": {**config, "partner_college_ids": ["college"]}}, 422)
    check("Templates require company write access, reject duplicate names, and exclude partner permissions", True)
    call("GET", f"/organizations/{org_id}/templates", outsider, status=404)
    call("DELETE", f"/organizations/{other_organization['_id']}/templates/{saved['_id']}", outsider, status=404)
    check("Template reads and deletes cannot cross companies", db.recruitment_templates.count_documents({"_id": saved["_id"]}) == 1)
    edited = deepcopy(saved["opening"])
    edited["title"] = "Adapted Backend Engineer"
    edited["criteria"][0]["guidance"] = "Observe a concrete retry and timeout example."
    reused = call("POST", f"/organizations/{org_id}/openings", owner, edited, 201)
    check("Reused templates are editable without changing the saved source or original opening rubric",
          reused["criteria"][0]["guidance"] != config["criteria"][0]["guidance"]
          and db.recruitment_templates.find_one({"_id": saved["_id"]})["opening"]["criteria"] == config["criteria"]
          and db.recruitment_openings.find_one({"_id": job["_id"]})["criteria"] == config["criteria"])
    call("DELETE", f"/organizations/{org_id}/templates/{saved['_id']}", owner)
    check("Removing a template retains all created openings and interviews", db.recruitment_openings.count_documents({"org_id": org_id}) == 2 and db.recruitment_bookings.count_documents({"org_id": org_id}) == 137)
    db.recruitment_templates.insert_many([{"_id": uuid4().hex, "org_id": org_id, "name": "Starter " + str(i),
        "name_key": "starter " + str(i), "opening": config, "created_at": now} for i in range(30)])
    first = call("GET", f"/organizations/{org_id}/templates", owner)
    second = call("GET", f"/organizations/{org_id}/templates?offset=25", owner)
    check("Thirty saved templates are reachable across pages", len(first["items"]) == 25 and first["has_more"] and len(second["items"]) == 5 and not second["has_more"])
    print(f"Completed {len(checks)} real-database listing/template checks. No real money or email.", flush=True)


if __name__ == "__main__":
    mongo = MongoClient(uri, tz_aware=True)
    try:
        with TestClient(app) as client:
            run(client, mongo[database])
    finally:
        mongo.drop_database(database)
        mongo.close()
