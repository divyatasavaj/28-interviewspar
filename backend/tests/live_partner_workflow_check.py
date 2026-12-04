"""Complete partnership-to-interview acceptance using a disposable LOCAL replica-set DB.

Only the generated interviewspar_demo_partner_check_* database is created/removed.
No real email, AI, payment, meeting or personal data is used.
"""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit
from uuid import uuid4

from bson import ObjectId
from bson.codec_options import CodecOptions
from fastapi.testclient import TestClient
from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
URI = os.getenv("MONGODB_URL", "mongodb://127.0.0.1:27037/?replicaSet=interviewspar_demo")
assert urlsplit(URI).hostname in {"localhost", "127.0.0.1", "::1"}, "Use a local replica set only."
DATABASE = "interviewspar_demo_partner_check_" + uuid4().hex[:20]
assert len(DATABASE) <= 63
os.environ.update(MONGODB_URL=URI, MONGODB_DATABASE=DATABASE,
    JWT_SECRET="synthetic-partner-acceptance-secret-with-enough-entropy",
    SMTP_HOST="", SMTP_FROM="", GROQ_API_KEY="", JUDGE0_API_URL="", JUDGE0_API_KEY="")

import main
from app.policies import TERMS_VERSION, PRIVACY_VERSION
from app.recruitment.core import key


def run(client, db):
    checks=[]
    def check(label, condition=True):
        assert condition, label
        checks.append(label)
        print("PASS " + label, flush=True)
    def section():
        # Independent scenarios in this in-process test should not wait a minute.
        # This does not change the limiter or any running application process.
        main.requests.clear()
    def call(method,path,actor=None,body=None,status=200):
        response=client.request(method,"/api/recruitment"+path,headers=actor["headers"] if actor else {},
            **({"json":body} if body is not None else {}))
        assert response.status_code==status,(method,path,response.status_code,response.text[:1200])
        return response.json()
    def account(name,admin=False):
        response=client.post("/api/auth/signup",json={"name":name,"email":name+"@example.com",
            "password":"PartnerAcceptance123", "accepted_terms":True,
            "terms_version":TERMS_VERSION,"privacy_version":PRIVACY_VERSION})
        assert response.status_code==201,response.text
        row=db.users.find_one({"email":name+"@example.com"})
        db.users.update_one({"_id":row["_id"]},{"$set":{"email_verified":True,"recruitment_admin":admin}})
        return {"id":str(row["_id"]),"email":row["email"],
                "headers":{"Authorization":"Bearer "+response.json()["access_token"]}}

    operator=account("operator",True)
    owner,college_owner,expert,student,outsider=[account(name) for name in ("company","college","expert","student","outsider")]
    call("GET","/partners/directory?org_id=missing",status=401)
    company=call("POST","/organizations",owner,{"name":"Synthetic Hiring Company","kind":"company",
        "legal_name":"PRIVATE BILLING COMPANY","address":"PRIVATE COMPANY ADDRESS","website":"https://example.com/company"},201)
    college=call("POST","/organizations",college_owner,{"name":"Synthetic College","kind":"college",
        "legal_name":"PRIVATE BILLING COLLEGE","address":"PRIVATE COLLEGE ADDRESS","website":"https://example.com/college"},201)
    foreign=call("POST","/organizations",outsider,{"name":"Unapproved Foreign Company","kind":"company"},201)
    own_admin=call("POST","/organizations",operator,{"name":"Operator Owned Company","kind":"company"},201)
    message="Synthetic organization evidence submitted for a controlled approval review."
    for organization,actor in [(company,owner),(college,college_owner),(own_admin,operator)]:
        call("POST",f"/organizations/{organization['_id']}/approval-request",actor,{"version":0,"message":message})
    call("POST",f"/organizations/{company['_id']}/approval-request",outsider,{"version":0,"message":message},404)
    call("POST",f"/organizations/{company['_id']}/verification",owner,{"version":1,"status":"approved","note":message},403)
    call("POST",f"/organizations/{own_admin['_id']}/verification",operator,{"version":1,"status":"approved","note":message},403)
    reviews=call("GET","/organization-reviews?status=pending",operator)
    check("Organizations explicitly request platform approval and admins cannot approve their own company",reviews["total"]==3)
    for organization in (company,college):
        call("POST",f"/organizations/{organization['_id']}/verification",operator,{"version":1,"status":"approved","note":message})
    call("POST",f"/organizations/{company['_id']}/verification",operator,{"version":1,"status":"approved","note":message},409)
    directory=call("GET",f"/partners/directory?org_id={company['_id']}",owner)
    other_directory=call("GET",f"/partners/directory?org_id={college['_id']}",college_owner)
    check("Opposite organizations discover approved portal members without billing or student data",
          len(directory["items"])==1 and len(other_directory["items"])==1
          and all("PRIVATE" not in str(result) for result in (directory,other_directory)))
    call("GET",f"/partners/directory?org_id={company['_id']}",outsider,status=404)
    partnership=call("POST",f"/organizations/{company['_id']}/partnerships",owner,
        {"partner_org_id":college["_id"],"message":"Please connect our hiring and placement teams."},201)
    def decide(collection,row,actor,org_id,action="accept",status=200):
        return call("POST",f"/{collection}/{row['_id']}/actions",actor,
            {"org_id":org_id,"version":row["version"],"action":action,"message":"Controlled bilateral workflow decision."},status)
    decide("partnerships",partnership,owner,company["_id"],status=403)
    decide("partnerships",partnership,operator,college["_id"],status=403)
    decide("partnerships",partnership,outsider,college["_id"],status=404)
    partnership=decide("partnerships",partnership,college_owner,college["_id"])
    check("Only the other organization's authorized representative accepts its partnership",partnership["status"]=="active")

    section()
    opening_body={"title":"Backend Engineer","domain":"Backend","experience":"Early career",
        "skills":["APIs","SQL"],"description":"Build reliable APIs and explain database correctness decisions.",
        "instructions":"Discuss practical retry and transaction behavior.","partner_college_ids":[],
        "criteria":[{"id":"reasoning","label":"Technical reasoning","max_score":5,
                     "guidance":"Explain an approach with a concrete example and edge cases."}]}
    call("POST",f"/organizations/{foreign['_id']}/openings",outsider,opening_body,409)
    call("POST",f"/organizations/{company['_id']}/openings",owner,{**opening_body,"partner_college_ids":[college["_id"]]},422)
    first=call("POST",f"/organizations/{company['_id']}/openings",owner,opening_body,201)
    second=call("POST",f"/organizations/{company['_id']}/openings",owner,{**opening_body,"title":"Backend Engineer Second Batch"},201)
    first_drive=call("POST",f"/organizations/{company['_id']}/collaborations",owner,
        {"partner_org_id":college["_id"],"opening_id":first["_id"],"message":"Please arrange interviews for this backend opening."},201)
    first_drive=decide("collaborations",first_drive,college_owner,college["_id"])
    available=call("GET",f"/organizations/{college['_id']}/partner-opportunities",college_owner)
    check("College can discover a partner company's open roles before requesting interviews",len(available["items"])==2)
    second_drive=call("POST",f"/organizations/{college['_id']}/collaborations",college_owner,
        {"partner_org_id":company["_id"],"opening_id":second["_id"],"message":"Our college requests interviews for this company opening."},201)
    second_drive=decide("collaborations",second_drive,owner,company["_id"])
    check("Company and college can each request interviews and the counterpart must agree",
          first_drive["status"]==second_drive["status"]=="active")
    placement=call("POST",f"/organizations/{college['_id']}/students",college_owner,{"name":"Synthetic Student","email":student["email"]},201)
    call("POST",f"/invitations/{placement['id']}/accept",student,{"consent":True,"share_with_employers":True})
    roster=call("GET",f"/organizations/{college['_id']}/student-status",college_owner)
    pupil=roster["items"][0]
    call("POST",f"/openings/{first['_id']}/referrals",college_owner,{"student_id":pupil["_id"]},409)
    call("POST",f"/students/{pupil['_id']}/screening",college_owner,
        {"version":pupil["version"],"outcome":"passed","note":"Passed controlled college initial screening."})
    referral=call("POST",f"/openings/{first['_id']}/referrals",college_owner,{"student_id":pupil["_id"]},201)
    check("Passed, consented referrals create a student-owned interview invitation without exposing its private link",
          "path" not in referral and "token" not in str(referral))
    invitation=next(row for row in call("GET","/workspace",student)["invitations"] if row.get("booking_id")==referral["booking_id"])
    begin=(datetime.now(timezone.utc)+timedelta(days=2)).replace(second=0,microsecond=0)
    windows=[{"start":(begin-timedelta(hours=2)).isoformat(),"end":(begin+timedelta(days=1)).isoformat()}]
    call("POST",f"/invitations/{invitation['_id']}/accept",student,{"consent":True,"availability":windows})
    check("A referred student accepts interview sharing and availability separately",call("GET",f"/bookings/{referral['booking_id']}",student)["status"]=="awaiting_assignment")

    section()
    call("POST","/professional",expert,{"headline":"Synthetic backend interviewer","experience_years":6,
        "expertise":["Backend","SQL"],"professional_url":"https://example.com/expert",
        "evidence":"PRIVATE professional evidence used only for synthetic administrator verification.","availability":windows})
    call("POST",f"/professionals/{expert['id']}/verification",operator,{"status":"approved","note":message})
    vacancy=call("POST",f"/organizations/{company['_id']}/interviewer-opportunities",owner,
        {"title":"Backend interview engagement","domain":"Backend","expertise":["Backend","SQL"],
         "min_experience_years":3,"planned_interviews":10,"fee_per_interview_minor":100000,"description":"Conduct evidence-based backend interviews for an early-career hiring batch.","opening_id":first["_id"]},201)
    call("GET","/interviewer-opportunities",student,status=403)
    board=call("GET","/interviewer-opportunities",expert)
    application=call("POST",f"/interviewer-opportunities/{vacancy['_id']}/applications",expert,
        {"note":"I have relevant backend interviewing experience and can cover this batch.","share_consent":True,"conflict_clear":True,"accept_terms":True,"opportunity_version":vacancy["version"]},201)
    call("GET",f"/interviewer-opportunities/{vacancy['_id']}/applications",outsider,status=404)
    applicants=call("GET",f"/interviewer-opportunities/{vacancy['_id']}/applications",owner)
    check("Approved professionals apply with consent; public work and company applicant lists omit private verification evidence",
          len(board["items"])==1 and len(applicants["items"])==1 and "PRIVATE" not in str(applicants))
    call("POST",f"/interviewer-applications/{application['_id']}/actions",owner,{"version":application["version"],"action":"accept"})
    allocated=call("GET",f"/work-allocations?org_id={company['_id']}",owner)["items"]
    check("Accepting the application allocates the whole posted batch and agreed scorecard",len(allocated)==1 and allocated[0]["allocated_interviewer_id"]==expert["id"] and allocated[0]["total_fee_minor"]==1000000)
    bid=referral["booking_id"]
    def booking(actor=owner,record=bid):
        return call("GET",f"/bookings/{record}",actor)
    def action(actor,name,**extra):
        return call("POST",f"/bookings/{bid}/actions",actor,{"version":booking(actor)["version"],"action":name,**extra})
    assignment={"version":booking()["version"],"allocation_id":vacancy["_id"],"start":begin.isoformat(),
        "end":(begin+timedelta(minutes=30)).isoformat(),"meeting_url":"https://example.com/private-interview-room"}
    call("POST",f"/bookings/{bid}/assignment",outsider,assignment,404)
    offered=call("POST",f"/bookings/{bid}/assignment",owner,assignment)
    direct=call("POST",f"/openings/{first['_id']}/candidates",owner,{"candidates":[{"name":"Synthetic Student","email":student["email"],"round_label":"Direct second round"}]},201)["invitations"][0]
    call("POST",f"/invitations/{direct['id']}/accept",student,{"consent":True,"availability":windows})
    overlap={**assignment,"version":booking(owner,direct["booking_id"])["version"]}
    call("POST",f"/bookings/{direct['booking_id']}/assignment",owner,overlap,409)
    check("Company books students from accepted work; outsider and overlapping appointments are refused",offered["status"]=="offered")

    section()
    quotation_queue=call("GET","/quote-queue",operator)
    call("GET","/quote-queue",owner,status=403)
    check("An offered candidate assignment appears in the administrator's quotation work queue",
          any(row['_id']==bid for row in quotation_queue['items']))
    policy=call("POST","/pricing",operator,{"name":"Synthetic explicit pricing","currency":"INR","base_fee_minor":100000,
        "company_fee_type":"fixed","company_fee_value":10000,"commission_type":"fixed","commission_value":10000,
        "company_tax_bps":1800,"company_tax_basis":"company_fee","interviewer_tax_bps":1800,"withholding_bps":100,
        "tax_notes":"PRIVATE internal test pricing assumptions. No valid tax invoice.","mode":"test"},201)
    call("POST",f"/bookings/{bid}/quote",operator,{"version":booking(operator)["version"],"policy_id":policy["_id"]},201)
    call("POST",f"/bookings/{bid}/quote/approve",owner,{"version":booking()["version"]})
    company_quote,expert_quote=booking()["quote"],booking(expert)["quote"]
    check("Company sees the bundled service and tax, expert sees agreed compensation, and internal margins remain admin-only",
          company_quote["company_subtotal_minor"]==110000 and company_quote["company_total_minor"]==111800
          and expert_quote["interviewer_net_minor"]==87200
          and not any(field in str(company_quote)+str(expert_quote) for field in ["commission_minor","company_fee_minor","base_fee_minor","PRIVATE"]))
    action(expert,"accept_offer",conflict_clear=True)
    action(student,"join")
    action(expert,"join")
    current=booking(expert)
    call("POST",f"/bookings/{bid}/evaluation",expert,{"version":current["version"],
        "ratings":[{"criterion_id":"reasoning","score":4,"evidence":"Explained retry behavior with a concrete database example."}],
        "strengths":"Clear practical reasoning with specific evidence.","improvements":"Explore failure recovery edge cases more deeply.",
        "recommendation":"advance","internal_notes":"PRIVATE HIRING NOTE"})
    action(owner,"review")
    action(owner,"shortlist",note="Advance based on the reviewed interview evidence.")
    assert booking(student)["evaluation"] is None
    action(owner,"release_feedback",release_to_college=True)
    released=booking(student)
    learner=call("GET","/learner-overview",student)
    check("The same learner account practises and receives company feedback only after review and release",
          released["decision"]=="shortlist" and released["evaluation"] and "PRIVATE" not in str(released)
          and learner["interviews"]["total"]==2 and "PRIVATE" not in str(learner))
    company_statement=call("GET",f"/bookings/{bid}/statement",owner)
    expert_statement=call("GET",f"/bookings/{bid}/statement",expert)
    admin_statement=call("GET",f"/bookings/{bid}/statement",operator)
    check("Role-scoped statements retain payable tax totals and keep the complete admin audit breakdown",
          company_statement["valid_tax_invoice"] is False and "company_fee_minor" not in str(company_statement)
          and "commission_minor" not in str(expert_statement) and admin_statement["quote"]["commission_minor"]==10000)

    section()
    db.users.update_one({"_id":ObjectId(student["id"])},{"$set":{"resume":{"raw_text":"PRIVATE PRACTICE RESUME"}}})
    stamp=datetime.now(timezone.utc)
    db.recruitment_students.insert_many([{"_id":key(college["_id"],f"bulk-{index}@example.com"),"org_id":college["_id"],
        "name":f"Bulk Student {index:03d}","email":f"bulk-{index}@example.com","status":"invited","screening":"pending",
        "share_with_employers":False,"version":0,"created_at":stamp+timedelta(seconds=index)} for index in range(105)])
    status=call("GET",f"/organizations/{college['_id']}/student-status?q=Bulk&offset=100",college_owner)
    learner_status=call("GET",f"/organizations/{college['_id']}/student-status?q=student@example.com&participation=accepted",college_owner)
    call("GET",f"/organizations/{college['_id']}/student-status",outsider,status=404)
    check("College can page beyond 100 students, filter status and retain truthful whole-cohort totals",
          status["total"]==105 and len(status["items"])==5 and status["summary"]["students"]==106
          and learner_status["total"]==1 and learner_status["items"][0]["latest_interview"]["decision"]=="shortlist")
    check("College status excludes private practice, finance, meeting links and internal hiring notes",
          all(secret not in str(learner_status) for secret in ["PRIVATE","meeting_url","commission_minor","internal_notes","raw_text"]))
    db.recruitment_bookings.insert_many([{
        "_id":key(college['_id'],'history',str(index)),"org_id":company['_id'],"org_name":"Synthetic Company",
        "job_id":first['_id'],"job_snapshot":{"title":"Historical backend interview","criteria":[]},
        "college_id":college['_id'],"college_consent":True,"candidate_email":student['email'],
        "candidate_user_id":student['id'],"candidate_name":"Synthetic Student","round_key":"history-"+str(index),
        "round_label":"Historical round","status":"reviewed","version":0,
        "created_at":stamp-timedelta(days=index+1),"evaluation":{"internal_notes":"PRIVATE"},
    } for index in range(101)])
    history=call("GET",f"/organizations/{college['_id']}/placement-progress?student_id={pupil['_id']}&offset=100&sort=newest",college_owner)
    db.recruitment_students.insert_one({"_id":"foreign-student","org_id":foreign['_id'],"email":"foreign@example.com"})
    call("GET",f"/organizations/{college['_id']}/placement-progress?student_id=foreign-student",college_owner,status=404)
    check("Expanded student history reaches older rounds without crossing college or release boundaries",
          history['total']==102 and len(history['items'])==2 and "PRIVATE" not in str(history)
          and all(row['college_id']==college['_id'] and row['evaluation'] is None for row in history['items']))
    partnership=call("GET",f"/organizations/{company['_id']}/partnerships",owner)["items"][0]
    decide("partnerships",partnership,college_owner,college["_id"],action="end")
    call("POST",f"/openings/{second['_id']}/referrals",college_owner,{"student_id":pupil["_id"]},409)
    check("Ending a partnership blocks new referrals while preserving existing interview history",
          booking(student)["evaluation"]["revision"]==1 and call("GET",f"/organizations/{college['_id']}/partner-openings",college_owner)["items"]==[])
    print("Partnership workflow checks passed: "+str(len(checks)),flush=True)


mongo=MongoClient(URI,serverSelectionTimeoutMS=5000)
try:
    with TestClient(main.app) as client:
        run(client,mongo[DATABASE].with_options(codec_options=CodecOptions(tz_aware=True)))
finally:
    assert DATABASE.startswith("interviewspar_demo_partner_check_")
    mongo.drop_database(DATABASE)
    mongo.close()
    print("Disposable partnership verification database cleaned.",flush=True)
