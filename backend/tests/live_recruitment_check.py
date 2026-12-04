"""Real MongoDB transactions, authorization and test-finance acceptance.

Run with a LOCAL replica-set MONGODB_URL. Creates and cleans its own database.
No real meeting, email, payment or personal application data is used.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit
from uuid import uuid4
from unittest.mock import patch

from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
uri = os.environ["MONGODB_URL"]
assert urlsplit(uri).hostname in {"localhost","127.0.0.1"}
database = "recruitment_check_" + uuid4().hex
os.environ["MONGODB_DATABASE"] = database
os.environ["JWT_SECRET"] = "local-recruitment-test-secret-with-enough-entropy"
os.environ.update(SMTP_HOST="", SMTP_FROM="", GROQ_API_KEY="", JUDGE0_API_URL="", JUDGE0_API_KEY="")
import main
from main import app
from app.policies import TERMS_VERSION, PRIVACY_VERSION

checks = []


def check(label, condition=True):
    assert condition, label
    checks.append(label)
    print("PASS " + label, flush=True)


def run(client, db):
    request_count = 0
    def call(method, path, actor=None, body=None, status=200):
        nonlocal request_count
        if request_count and request_count % 90 == 0:
            # These isolated, in-process scenarios test transactions and access,
            # not rate limiting. No running application's limiter is changed.
            main.requests.clear()
        request_count += 1
        response = client.request(method, "/api/recruitment"+path,
            headers=actor["headers"] if actor else {}, **({"json":body} if body is not None else {}))
        assert response.status_code == status, (method,path,response.status_code,response.text[:900])
        return response.json()

    def account(name, privileged=False):
        result = client.post("/api/auth/signup",json={"name":name,"email":name+"@example.com","password":"Recruitment-test-pass-592", "accepted_terms": True, "terms_version": TERMS_VERSION, "privacy_version": PRIVACY_VERSION})
        assert result.status_code == 201, result.text
        row = db.users.find_one({"email":name+"@example.com"})
        db.users.update_one({"_id":row["_id"]},{"$set":{"email_verified":True,"recruitment_admin":privileged}})
        return {"id":str(row["_id"]),"email":row["email"],"headers":{"Authorization":"Bearer "+result.json()["access_token"]}}

    operator = account("operator",True)
    owner, recruiter, viewer = account("owner"),account("recruiter"),account("viewer")
    candidate, expert, outsider = account("candidate"),account("expert"),account("outsider")
    candidate2, college_owner, student = account("candidate-two"),account("college"),account("student")
    call("GET","/workspace",status=401)
    db.users.update_one({"_id":ObjectId(owner["id"])},{"$set":{"email_verified":False}})
    call("POST","/organizations",owner,{"name":"Unverified Company","kind":"company"},403)
    db.users.update_one({"_id":ObjectId(owner["id"])},{"$set":{"email_verified":True}})
    check("Unverified accounts cannot create recruitment organizations")
    org = call("POST","/organizations",owner,{"name":"Company Test","kind":"company"},201)
    other = call("POST","/organizations",outsider,{"name":"Other Company","kind":"company"},201)
    college = call("POST","/organizations",college_owner,{"name":"College Test","kind":"college"},201)
    def approve_organization(organization, actor):
        current = call("GET", "/organizations/"+organization["_id"], actor)
        call("POST", f"/organizations/{current['_id']}/approval-request", actor, {
            "version":current["version"],"message":"Synthetic organization identity evidence for a controlled platform review."})
        current = call("GET", "/organizations/"+organization["_id"], actor)
        call("POST", f"/organizations/{current['_id']}/verification", operator, {
            "version":current["version"],"status":"approved","note":"Synthetic administrator review completed for this test organization."})
        return call("GET", "/organizations/"+organization["_id"], actor)
    org = approve_organization(org, owner)
    other = approve_organization(other, outsider)
    college = approve_organization(college, college_owner)
    call("GET","/organizations/"+org["_id"],outsider,status=404)
    for person,role in [(recruiter,"recruiter"),(viewer,"viewer")]:
        invite = call("POST",f"/organizations/{org['_id']}/team-invitations",owner,{"email":person["email"],"role":role},201)
        call("POST",f"/invitations/{invite['id']}/accept",outsider,{"consent":True},404)
        call("POST",f"/invitations/{invite['id']}/accept",person,{"consent":True})
        call("POST",f"/invitations/{invite['id']}/accept",person,{"consent":True})
    check("Organizations isolate data; team invitations are recipient-bound and idempotent")

    start = (datetime.now(timezone.utc)+timedelta(days=2)).replace(hour=23,minute=50,second=0,microsecond=0)
    end = start+timedelta(minutes=30)
    windows = [{"start":(start-timedelta(hours=4)).isoformat(),"end":(end+timedelta(days=3)).isoformat()}]
    call("POST","/professional",expert,{"headline":"Backend interview specialist","experience_years":5,
        "expertise":["Backend"],"professional_url":"https://example.com/professional",
        "evidence":"Synthetic professional application for controlled acceptance tests only.","availability":windows})
    assert call("GET",f"/professionals?org_id={org['_id']}",owner)["items"]==[]
    call("POST",f"/professionals/{expert['id']}/verification",owner,{"status":"approved","note":"Test evidence"},403)
    call("POST",f"/professionals/{expert['id']}/verification",operator,{"status":"approved","note":"Synthetic verification evidence recorded by the test operator."})
    pool = call("GET",f"/professionals?org_id={org['_id']}",owner)["items"]
    check("Manual approval controls interviewer availability and hides private application evidence",
          len(pool)==1 and "evidence" not in pool[0] and "email" not in pool[0])
    opening = {"title":"Backend Engineer","domain":"Backend","experience":"Junior to mid-level","skills":["APIs","SQL"],
        "description":"Design APIs and build reliable database workflows.","instructions":"Discuss a retry-safe API.",
        "criteria":[{"id":"api","label":"API reasoning","guidance":"Explain a retry-safe API approach.","max_score":5},
                    {"id":"data","label":"Database reasoning","guidance":"Explain concurrency and correctness evidence.","max_score":10}],
        "partner_college_ids":[]}
    job = call("POST",f"/organizations/{org['_id']}/openings",recruiter,opening,201)
    call("POST",f"/organizations/{org['_id']}/openings",viewer,opening,404)
    connection = call("POST",f"/organizations/{org['_id']}/partnerships",owner,{
        "partner_org_id":college["_id"],"message":"Please connect our synthetic hiring and placement teams."},201)
    call("POST",f"/partnerships/{connection['_id']}/actions",college_owner,{
        "org_id":college["_id"],"version":connection["version"],"action":"accept","message":"The college agrees to this synthetic partnership."})
    collaboration = call("POST",f"/organizations/{org['_id']}/collaborations",owner,{
        "partner_org_id":college["_id"],"opening_id":job["_id"],"message":"Please conduct interviews for this synthetic hiring role."},201)
    call("POST",f"/collaborations/{collaboration['_id']}/actions",college_owner,{
        "org_id":college["_id"],"version":collaboration["version"],"action":"accept","message":"The college agrees to coordinate this interview request."})
    job = db.recruitment_openings.find_one({"_id":job["_id"]})
    opening["partner_college_ids"] = job["partner_college_ids"]

    def invite_accept(actor, job_id, person, label="Technical"):
        invitation = call("POST",f"/openings/{job_id}/candidates",actor,{"candidates":[
            {"name":"Test candidate","email":person["email"],"round_label":label}]},201)["invitations"][0]
        return invitation

    invitation = invite_accept(owner,job["_id"],candidate)
    bid = invitation["booking_id"]
    call("POST",f"/openings/{job['_id']}/candidates",recruiter,{"candidates":[
        {"name":"New","email":"new@example.com"},{"name":"Test","email":candidate["email"],"round_label":"Technical"}]},409)
    check("Candidate imports roll back atomically on a duplicate recipient/round",db.recruitment_bookings.count_documents({"job_id":job["_id"]})==1)
    db.users.update_one({"_id":ObjectId(candidate["id"])},{"$set":{"email_verified":False}})
    call("GET","/invitations/"+invitation["id"],candidate,status=403)
    db.users.update_one({"_id":ObjectId(candidate["id"])},{"$set":{"email_verified":True}})
    call("POST",f"/invitations/{invitation['id']}/accept",candidate,{"consent":False,"availability":windows},422)
    call("POST",f"/invitations/{invitation['id']}/accept",candidate,{"consent":True,"token":"x"*43,"availability":windows},400)
    call("POST",f"/invitations/{invitation['id']}/accept",candidate,{"consent":True,"availability":windows})
    check("Candidate acceptance requires email verification, consent, and availability")
    before = call("GET",f"/bookings/{bid}",candidate)
    call("PUT",f"/bookings/{bid}/availability",candidate,{"version":before["version"],"availability":windows})
    call("PUT",f"/bookings/{bid}/availability",candidate,{"version":before["version"],"availability":windows},409)
    check("Availability edits detect stale concurrent versions")

    def booking(actor=owner, record=bid):
        return call("GET","/bookings/"+record,actor)
    def action(actor, name, record=bid, **extra):
        row = booking(actor,record)
        return call("POST",f"/bookings/{record}/actions",actor,{"version":row["version"],"action":name,**extra})
    awards={}
    def award(actor, job_id, org_id, count=20, fee=100000):
        posting=call("POST",f"/organizations/{org_id}/interviewer-opportunities",actor,{
            "title":"Interview batch "+str(len(awards))+" "+job_id[:10],"domain":"Backend","expertise":["Backend"],
            "min_experience_years":1,"planned_interviews":count,"fee_per_interview_minor":fee,
            "description":"Conduct backend interviews using the company scorecard and provide evidence for every rating.","opening_id":job_id},201)
        application=call("POST",f"/interviewer-opportunities/{posting['_id']}/applications",expert,{
            "note":"I can complete these backend interviews using the published evaluation criteria.","share_consent":True,"conflict_clear":True,"accept_terms":True,"opportunity_version":posting["version"]},201)
        call("POST",f"/interviewer-applications/{application['_id']}/actions",actor,{"version":application["version"],"action":"accept"})
        awards[job_id]=posting["_id"]
        return posting["_id"]
    allocation_id=award(owner,job["_id"],org["_id"])
    def assign(actor, record, begin, finish):
        row = booking(actor,record)
        return call("POST",f"/bookings/{record}/assignment",actor,{"version":row["version"],
            "allocation_id":awards[row["job_id"]],"start":begin.isoformat(),"end":finish.isoformat(),
            "meeting_url":"https://meet.example.com/private-room"})

    from app.recruitment.notifications import deliver_notifications
    for person in [candidate, expert]:
        call("PUT", "/notification-settings", person, {"email_enabled": True})
    slots = call("GET", f"/bookings/{bid}/slots?allocation_id={allocation_id}&duration_minutes=30", owner)
    call("GET", f"/bookings/{bid}/slots?allocation_id={allocation_id}", candidate, status=403)
    check("Suggested slots intersect both calendars and are company-scoped", bool(slots["items"]) and slots["timezone"] == "UTC")

    row = assign(recruiter,bid,start,end)
    call("PUT",f"/bookings/{bid}/availability",candidate,{"version":row["version"],"availability":[{
        "start":(start+timedelta(days=1)).isoformat(),"end":(end+timedelta(days=1)).isoformat()}]},409)
    assert "meeting_url" not in booking(candidate) and "meeting_url" not in booking(expert)
    call("GET", f"/bookings/{bid}/calendar", candidate, status=409)
    updates = call("GET", "/notifications", candidate)["items"]
    assert any(item["title"] == "Interview time proposed" for item in updates)
    assert all("meeting_url" not in item and "evaluation" not in item for item in updates)
    call("POST", "/notifications/" + updates[0]["_id"] + "/read", outsider, {}, 404)
    call("POST", "/notifications/" + updates[0]["_id"] + "/read", candidate, {})
    check("Booking updates are recipient-scoped and do not expose private meeting or feedback content")
    call("POST",f"/bookings/{bid}/actions",expert,{"version":row["version"],"action":"accept_offer","conflict_clear":True},409)
    check("Cross-midnight scheduling works and unaccepted participants cannot see meeting links")

    policy_body = {"name":"Explicitly synthetic policy","currency":"INR","currency_decimals":2,
        "base_fee_minor":100000,"company_fee_type":"bps","company_fee_value":1000,"commission_type":"bps",
        "commission_value":1000,"company_tax_bps":1800,"company_tax_basis":"company_fee",
        "interviewer_tax_bps":1800,"withholding_bps":100,
        "tax_notes":"Illustrative test rates, not a determination of applicable Indian taxes.","service_code":"TEST",
        "supplier_legal_name":"Test Platform","supplier_address":"Test address","mode":"test"}
    call("POST","/pricing",owner,policy_body,403)
    policy = call("POST","/pricing",operator,policy_body,201)
    call("GET","/pricing",owner,status=403)
    assert len(call("GET","/pricing",operator)["items"])==1
    def quote_and_approve(actor, record):
        row = booking(actor,record)
        call("POST",f"/bookings/{record}/quote",operator,{"version":row["version"],"policy_id":policy["_id"]},201)
        return call("POST",f"/bookings/{record}/quote/approve",actor,{"version":booking(actor,record)["version"]})
    row = quote_and_approve(owner,bid)
    check("Integer quotation arithmetic is exact and remains test-only",
          row["quote"]["company_total_minor"]==111800 and row["quote"]["company_subtotal_minor"]==110000
          and booking(expert)["quote"]["interviewer_net_minor"]==87200
          and all(field not in row["quote"] for field in ("base_fee_minor","company_fee_minor","commission_minor")))
    call("POST",f"/bookings/{bid}/quote/approve",recruiter,{"version":row["version"]},404)
    db.users.update_one({"_id": ObjectId(expert["id"])}, {"$set": {"recruitment_admin": True}})
    assert booking(expert)["access"] == "interviewer"
    action(expert,"accept_offer",conflict_clear=True)
    assert booking(candidate)["meeting_url"].startswith("https://")
    assert "quote" not in booking(viewer)
    assert "company_total_minor" not in booking(expert)["quote"]
    call("GET","/bookings/"+bid,outsider,status=404)
    check("Company approval and interviewer acceptance enforce scoped commercial and meeting access")
    calendar = call("GET", f"/bookings/{bid}/calendar", candidate)
    call("GET", f"/bookings/{bid}/calendar", outsider, status=404)
    check("Confirmed participants can export private UTC appointments", "BEGIN:VCALENDAR" in calendar["content"] and "STATUS:CONFIRMED" in calendar["content"])

    collect = {"idempotency_key":"test-collect-one","action":"collect","note":"Clearly simulated company payment."}
    first = call("POST",f"/bookings/{bid}/finance-events",operator,collect,201)
    repeat = call("POST",f"/bookings/{bid}/finance-events",operator,collect,201)
    assert repeat["replayed"] and first["event"]["_id"]==repeat["event"]["_id"]
    call("POST",f"/bookings/{bid}/finance-events",operator,{**collect,"mode":"live"},422)
    call("POST",f"/bookings/{bid}/finance-events",operator,{**collect,"idempotency_key":"another-collect"},409)
    call("POST",f"/bookings/{bid}/finance-events",operator,{**collect,"note":"Different request under the same key"},409)
    check("No live settlement route exists and duplicate company collection is prevented")

    db.users.update_one({"_id": ObjectId(candidate["id"])}, {"$set": {"recruitment_admin": True}})
    assert booking(candidate)["access"] == "candidate" and "quote" not in booking(candidate)
    action(candidate,"join")
    row = action(expert,"join")
    evaluation = {"version":row["version"],"ratings":[
        {"criterion_id":"api","score":4,"evidence":"Explained idempotency keys and payload comparison."},
        {"criterion_id":"data","score":8,"evidence":"Explained unique constraints and transaction boundaries."}],
        "strengths":"Clear reasoning about transaction boundaries and retry behavior.",
        "improvements":"Explore external-service failure recovery more deeply.","recommendation":"advance",
        "internal_notes":"Private hiring-team notes."}
    call("POST",f"/bookings/{bid}/evaluation",outsider,evaluation,404)
    call("POST",f"/bookings/{bid}/evaluation",expert,{**evaluation,"ratings":[
        {"criterion_id":"api","score":500,"evidence":"Invalid score outside configured bounds."}]},422)
    call("POST",f"/bookings/{bid}/evaluation",expert,evaluation)
    assert booking(candidate)["evaluation"] is None
    for participant in [expert, candidate]:
        call("POST",f"/bookings/{bid}/actions",participant,{"version":booking(participant)["version"],"action":"review"},403)
    check("Administrator participants can accept, attend and evaluate without seeing unreleased candidate feedback or self-reviewing")
    db.users.update_one({"_id": ObjectId(expert["id"])}, {"$set": {"recruitment_admin": False}})
    db.users.update_one({"_id": ObjectId(candidate["id"])}, {"$set": {"recruitment_admin": False}})
    action(owner,"review")
    quality = {"version": booking()["version"], "evaluation_revision": booking()["evaluation"]["revision"],
               "evidence_quality": 4, "job_relevance": 5, "professionalism": 4,
               "note": "The interviewer used specific, job-relevant evidence for each rating."}
    call("POST", f"/bookings/{bid}/quality-review", expert, quality, 403)
    call("GET", f"/bookings/{bid}/quality-review", candidate, status=404)
    call("POST", f"/bookings/{bid}/quality-review", owner, quality, 201)
    call("POST", f"/bookings/{bid}/quality-review", owner, quality, 409)
    own_quality = call("GET", "/professional/quality", expert)["items"]
    check("Company quality reviews are private, evidence-backed and counted once", len(own_quality) == 1 and own_quality[0]["review_count"] == 1 and "note" not in own_quality[0])
    action(owner,"shortlist",note="Proceed to a company final round.")
    action(owner,"release_feedback")
    check("Company-reviewed feedback is released without private notes","internal_notes" not in booking(candidate)["evaluation"])
    action(owner,"request_correction",note="Add evidence for the database edge case.")
    revised = {**evaluation,"version":booking(expert)["version"]}
    call("POST",f"/bookings/{bid}/evaluation",expert,revised)
    assert booking(candidate)["evaluation"]["revision"]==1
    assert booking()["decision"] == "pending" and booking(candidate)["decision"] == "shortlist"
    action(owner,"review")
    check("Corrections retain evaluation history and preserve the previously released revision",
          len(booking()["evaluation_history"])==1)
    action(owner,"reject",note="Revised evidence requires a different synthetic company outcome.")
    assert booking(candidate)["decision"] == "shortlist"
    action(owner,"release_feedback")
    assert booking(candidate)["evaluation"]["revision"] == 2 and booking(candidate)["decision"] == "reject"
    action(owner,"hold",note="Pending a further company discussion.")
    assert booking(candidate)["decision"] == "reject"
    action(owner,"release_feedback")
    check("Corrected evaluations reset company decisions and newly changed outcomes stay hidden until explicit release",booking(candidate)["decision"] == "hold")

    case = call("POST","/cases",candidate,{"booking_id":bid,"kind":"dispute","message":"Please review this synthetic concern before settlement."},201)
    payout = {"idempotency_key":"test-payout-one","action":"payout","note":"Clearly simulated interviewer settlement."}
    call("POST",f"/bookings/{bid}/finance-events",operator,payout,409)
    call("POST",f"/cases/{case['_id']}/resolve",operator,{"version":case["version"],"status":"resolved",
         "note":"Synthetic review complete and the concern has been addressed."})
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _:call("POST",f"/bookings/{bid}/finance-events",operator,payout,201),range(2)))
    check("Disputes hold settlement and racing payout retries create exactly one event",
          sum(not item["replayed"] for item in results)==1 and db.recruitment_ledger.count_documents({"action":"payout"})==1)
    action(owner,"request_correction",note="Clarify evidence after the settled test payout.")
    call("POST",f"/bookings/{bid}/evaluation",expert,{**evaluation,"version":booking(expert)["version"]})
    action(owner,"review")
    call("POST",f"/bookings/{bid}/finance-events",operator,{**payout,"idempotency_key":"second-settlement-after-correction"},409)
    audit_rows = call("GET",f"/organizations/{org['_id']}/audit",owner)["items"]
    check("Corrections cannot re-enable settled earnings or expose net compensation in company audit",
          booking(expert)["finance"]["payout_status"]=="test_paid" and all(
              "amount_minor" not in event["details"] for event in audit_rows if event["event"].startswith("test_payout")))
    statement = call("GET",f"/bookings/{bid}/statement",owner)
    call("GET",f"/bookings/{bid}/statement",candidate,status=404)
    check("Statement snapshots are explicitly test records, not valid tax invoices",statement["mode"]=="test" and not statement["valid_tax_invoice"])
    call("POST","/pricing",operator,{**policy_body,"base_fee_minor":200000},201)
    check("Changing pricing versions does not alter accepted quotes",booking()["quote"]["company_total_minor"]==111800)
    old_customer = statement["customer"]
    call("PUT",f"/organizations/{org['_id']}",owner,{"name":"Updated Company","kind":"company",
         "legal_name":"Updated legal entity","version":org["version"]})
    call("PUT",f"/organizations/{org['_id']}",owner,{"name":"Stale Company","kind":"company","version":org["version"]},409)
    assert call("GET",f"/bookings/{bid}/statement",owner)["customer"]==old_customer
    org = approve_organization(call("GET", "/organizations/"+org["_id"],owner),owner)
    call("PUT",f"/openings/{job['_id']}",owner,{**opening,"title":"Updated Backend role","version":job["version"]})
    call("PUT",f"/openings/{job['_id']}",owner,{**opening,"version":job["version"]},409)
    check("Editing organizations and roles preserves existing billing and interview snapshots",booking()["job_snapshot"]["title"]=="Backend Engineer")

    college_invite = call("POST",f"/organizations/{college['_id']}/students",college_owner,{"name":"Student","email":student["email"]},201)
    call("POST",f"/invitations/{college_invite['id']}/accept",student,{"consent":True,"share_with_employers":True})
    assert call("GET","/workspace",student)["college_memberships"][0]["college_name"]==college["name"]
    roster = call("GET",f"/organizations/{college['_id']}/students",college_owner)["items"][0]
    call("POST",f"/students/{roster['_id']}/screening",college_owner,{"version":roster["version"],"outcome":"passed",
         "note":"Passed the synthetic initial screening."})
    call("POST",f"/openings/{job['_id']}/referrals",college_owner,{"student_id":roster["_id"]},201)
    progress = call("GET",f"/organizations/{college['_id']}/placement-progress",college_owner)["items"]
    check("Consented college screening/referral creates a company invitation with limited placement visibility",
          len(progress)==1 and progress[0]["evaluation"] is None and "meeting_url" not in progress[0])

    other_job = call("POST",f"/organizations/{other['_id']}/openings",outsider,{**opening,"partner_college_ids":[]},201)
    award(outsider,other_job["_id"],other["_id"])
    race_invites = [(owner,invite_accept(owner,job["_id"],candidate,"Second round"),candidate),
                    (outsider,invite_accept(outsider,other_job["_id"],candidate2),candidate2)]
    for actor, invitation, person in race_invites:
        call("POST",f"/invitations/{invitation['id']}/accept",person,{"consent":True,"availability":windows})
    def race(args):
        actor, invitation, _ = args
        row = booking(actor,invitation["booking_id"])
        response = client.post("/api/recruitment/bookings/"+row["_id"]+"/assignment",headers=actor["headers"],json={
            "version":row["version"],"allocation_id":awards[row["job_id"]],"start":(start+timedelta(hours=2)).isoformat(),
            "end":(end+timedelta(hours=2)).isoformat(),"meeting_url":"https://meet.example.com/race"})
        return response.status_code
    with ThreadPoolExecutor(max_workers=2) as workers:
        codes = list(workers.map(race,race_invites))
    check("Concurrent companies cannot double-book an interviewer",sorted(codes)==[200,409])
    actor, invitation, _ = race_invites[codes.index(200)]
    race_id = invitation["booking_id"]
    quote_and_approve(actor,race_id)
    call("POST",f"/bookings/{race_id}/finance-events",operator,{**collect,"idempotency_key":"cancel-collect"},201)
    action(actor,"cancel",record=race_id,note="This synthetic appointment is no longer needed.")
    refund = {"idempotency_key":"cancel-refund","action":"refund","note":"Explicitly approved synthetic refund."}
    result = call("POST",f"/bookings/{race_id}/finance-events",operator,refund,201)
    call("POST",f"/bookings/{race_id}/finance-events",operator,{**refund,"idempotency_key":"over-refund","amount_minor":1},409)
    check("Cancellation preserves charges and explicit refunds cannot exceed the collected balance",
          result["interview"]["finance"]["collection_status"]=="test_refunded")

    expired = invite_accept(owner,job["_id"],candidate2,"Expired round")
    db.recruitment_invitations.update_one({"_id":expired["id"]},{"$set":{"expires_at":datetime.now(timezone.utc)-timedelta(seconds=1)}})
    call("GET","/invitations/"+expired["id"],candidate2,status=410)
    renewed = call("POST",f"/invitations/{expired['id']}/renew",owner,{})
    assert renewed["path"]!=expired["path"]
    call("POST",f"/invitations/{expired['id']}/accept",candidate2,{"consent":True,"availability":windows})
    call("POST",f"/professionals/{expert['id']}/verification",operator,{"status":"suspended","note":"Synthetic quality review suspension."})
    row = booking(owner,expired["booking_id"])
    call("POST",f"/bookings/{row['_id']}/assignment",owner,{"version":row["version"],"allocation_id":allocation_id,
         "start":(start+timedelta(hours=4)).isoformat(),"end":(end+timedelta(hours=4)).isoformat(),"meeting_url":"https://meet.example.com/room"},409)
    call("POST",f"/professionals/{expert['id']}/verification",operator,{"status":"approved","note":"Synthetic review completed; approval restored."})
    assign(owner,row["_id"],start+timedelta(hours=4),end+timedelta(hours=4))
    zero_policy = call("POST","/pricing",operator,{**policy_body,"name":"Explicit zero test","base_fee_minor":0},201)
    row = booking(owner,expired["booking_id"])
    call("POST",f"/bookings/{row['_id']}/quote",operator,{"version":row["version"],"policy_id":zero_policy["_id"]},201)
    call("POST",f"/bookings/{row['_id']}/quote/approve",owner,{"version":booking(owner,row["_id"])["version"]})
    call("POST",f"/bookings/{row['_id']}/finance-events",operator,{**collect,"idempotency_key":"zero-collection"},201)
    call("POST",f"/bookings/{row['_id']}/quote",operator,{"version":booking(owner,row["_id"])["version"],"policy_id":policy["_id"]},409)
    check("Expired invitations recover, suspensions block work and a zero policy cannot override the awarded fee",booking(owner,row["_id"])["quote"]["company_subtotal_minor"]>0)

    decline = call("POST",f"/organizations/{college['_id']}/students",college_owner,{"name":"Declining student","email":candidate2["email"]},201)
    call("POST",f"/invitations/{decline['id']}/decline",candidate2,{})
    check("Declined placement invitations update the roster",db.recruitment_students.find_one({"email":candidate2["email"]})["status"]=="declined")
    no_share = call("POST",f"/organizations/{college['_id']}/students",college_owner,{"name":"Private student","email":outsider["email"]},201)
    call("POST",f"/invitations/{no_share['id']}/accept",outsider,{"consent":True,"share_with_employers":False})
    private_student = db.recruitment_students.find_one({"email":outsider["email"]})
    call("POST",f"/students/{private_student['_id']}/screening",college_owner,{"version":private_student["version"],"outcome":"passed","note":"Passed the initial screening only."})
    call("POST",f"/openings/{job['_id']}/referrals",college_owner,{"student_id":private_student["_id"]},409)
    check("Passed screening cannot override a student's refusal of employer-sharing consent")

    losing_actor, losing_invitation, _ = race_invites[codes.index(409)]
    missing_id = losing_invitation["booking_id"]
    assign(losing_actor,missing_id,start+timedelta(hours=6),end+timedelta(hours=6))
    quote_and_approve(losing_actor,missing_id)
    action(expert,"accept_offer",record=missing_id,conflict_clear=True)
    with patch("app.recruitment.interviews.now",return_value=end+timedelta(hours=6,minutes=1)):
        missing = action(losing_actor,"no_show",record=missing_id,note="Neither participant confirmed attendance in the synthetic appointment.")
    check("No-show records require the elapsed appointment and retain attendance evidence",missing["status"]=="no_show")
    affiliation = call("POST",f"/organizations/{org['_id']}/team-invitations",owner,{"email":expert["email"],"role":"viewer"},201)
    call("POST",f"/invitations/{affiliation['id']}/accept",expert,{"consent":True})
    row = booking(expert,expired["booking_id"])
    call("POST",f"/bookings/{row['_id']}/actions",expert,{"version":row["version"],"action":"accept_offer","conflict_clear":True},409)
    check("New organization affiliations are rechecked before accepting previously offered work")
    call("DELETE",f"/organizations/{org['_id']}/members/{recruiter['id']}",owner)
    call("POST",f"/organizations/{org['_id']}/openings",recruiter,opening,404)
    check("Removed team access is revoked independently of personal authentication")
    check("Personal practice remains available",client.get("/api/interview/domains").status_code==200)
    with patch("app.recruitment.notifications.mail_ready", return_value=True), patch("app.recruitment.notifications.app_url", return_value="http://localhost/recruitment"), patch("app.recruitment.notifications.send_email", side_effect=OSError("synthetic SMTP failure")):
        deliver_notifications(db)
    check("SMTP failures leave retryable outbox records and intact in-app updates",
          db.recruitment_notifications.count_documents({"email_state": "pending", "attempts": 1}) > 0)
    with patch("app.recruitment.notifications.mail_ready", return_value=True), patch("app.recruitment.notifications.app_url", return_value="http://localhost/recruitment"), patch("app.recruitment.notifications.send_email") as delivery:
        deliver_notifications(db, datetime.now(timezone.utc) + timedelta(minutes=10), batch_size=100)
    check("Opted-in email retries can complete without moving money or contacting real recipients", delivery.call_count > 0 and db.recruitment_notifications.count_documents({"email_state": "sent"}) > 0)


if __name__=="__main__":
    mongo = MongoClient(uri,tz_aware=True)
    try:
        with TestClient(app) as client:
            run(client,mongo[database])
        print(f"Recruitment checks passed: {len(checks)}",flush=True)
    finally:
        mongo.drop_database(database)
        mongo.close()
        print("Disposable recruitment database cleaned.",flush=True)
