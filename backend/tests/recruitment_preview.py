"""Serve synthetic participant fixtures for manual recruitment acceptance.

MONGODB_URL must identify a local replica set. Builds the production UI, starts
private API/preview processes and seeds synthetic verified accounts plus an offer.
Open the printed origin, use the temporary account fixture, and stop with Ctrl-C.
No real mail, AI, meeting or payment provider is contacted.
PREVIEW_CODE_RUNNER=true may use an already configured loopback-only Judge0 VM.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[2]


def port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def main():
    uri = os.environ["MONGODB_URL"]
    if urlsplit(uri).hostname not in {"127.0.0.1", "localhost"}:
        raise SystemExit("Only a disposable local replica-set test is supported.")
    database = "r_ui_" + uuid4().hex
    api_port, web_port = port(), port()
    origin = f"http://127.0.0.1:{web_port}"
    runner = {}
    if os.getenv("PREVIEW_CODE_RUNNER") == "true":
        from dotenv import dotenv_values
        values = dotenv_values(ROOT/"backend"/".env")
        runner = {name: os.getenv(name, values.get(name) or "") for name in
                  ("JUDGE0_API_URL", "JUDGE0_API_KEY", "JUDGE0_AUTH_HEADER", "JUDGE0_API_HOST")}
        if urlsplit(runner["JUDGE0_API_URL"]).hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise SystemExit("The optional preview code runner must be a configured loopback-only isolated service.")
    env = {**os.environ, "MONGODB_URL": uri, "MONGODB_DATABASE": database,
           "JWT_SECRET": secrets.token_urlsafe(48), "CLIENT_ORIGIN": origin,
           "SMTP_HOST": "", "SMTP_FROM": "", "GROQ_API_KEY": "", "JUDGE0_API_URL": "",
           "API_PROXY_TARGET": f"http://127.0.0.1:{api_port}"}
    env.update(runner)
    processes = []
    mongo = MongoClient(uri, serverSelectionTimeoutMS=5000)
    with tempfile.TemporaryFile() as logs, tempfile.TemporaryDirectory(prefix="recruitment-ui-") as temporary:
        try:
            mongo.admin.command("ping")
            if database in mongo.list_database_names():
                raise RuntimeError("Disposable database collision.")
            built = subprocess.run(["npm", "run", "build"], cwd=ROOT/"frontend", env=env,
                                   stdout=logs, stderr=logs, timeout=90)
            if built.returncode:
                raise RuntimeError("Production UI build failed.")
            processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app",
                "--host", "127.0.0.1", "--port", str(api_port), "--no-access-log"],
                cwd=ROOT/"backend", env=env, stdout=logs, stderr=logs, start_new_session=True))
            processes.append(subprocess.Popen(["npm", "run", "preview", "--", "--host", "127.0.0.1",
                "--port", str(web_port), "--strictPort"], cwd=ROOT/"frontend", env=env,
                stdout=logs, stderr=logs, start_new_session=True))
            with httpx.Client(base_url=origin+"/api", timeout=15) as client:
                deadline = time.monotonic()+35
                while True:
                    if any(process.poll() is not None for process in processes):
                        raise RuntimeError("Isolated recruitment services could not start.")
                    try:
                        if client.get("/health").status_code==200:
                            break
                    except httpx.HTTPError:
                        pass
                    if time.monotonic()>deadline:
                        raise RuntimeError("Isolated recruitment services did not become ready.")
                    time.sleep(.2)
                accounts = {}
                tokens = {}
                password = "Synthetic-browser-password-723"
                policies = client.get("/policies").json()
                for role in ["company", "expert", "candidate", "operator", "college", "student", "teammate"]:
                    account = {"name": "Browser "+role, "email": "r-ui-"+role+"@example.com", "password": password,
                               "accepted_terms": True, "terms_version": policies["terms_version"], "privacy_version": policies["privacy_version"]}
                    response = client.post("/auth/signup", json=account)
                    if response.status_code!=201:
                        raise RuntimeError("Synthetic account setup failed.")
                    mongo[database].users.update_one({"email": account["email"]}, {"$set": {
                        "email_verified": True, "recruitment_admin": role=="operator"}})
                    accounts[role] = account
                    tokens[role] = response.json()["access_token"]
                fixture = Path(temporary)/"accounts.json"
                def call(method,path,role,body=None):
                    token=tokens[role]
                    response=client.request(method,'/recruitment'+path,headers={"Authorization":"Bearer "+token},json=body)
                    response.raise_for_status()
                    return response.json()
                org=call('POST','/organizations','company',{"name":"Browser Hiring Company","kind":"company"})
                opening=call('POST',f"/organizations/{org['_id']}/openings",'company',{
                    "title":"Backend Engineer","domain":"Backend","experience":"Early career","skills":["APIs","SQL"],
                    "description":"Build reliable APIs and explain database consistency decisions.",
                    "criteria":[{"id":"api","label":"API reasoning","max_score":5,"guidance":"Explain retries and support the approach with an example."}]})
                begin=(datetime.now(timezone.utc)+timedelta(days=2)).replace(hour=9,minute=0,second=0,microsecond=0)
                windows=[{"start":begin.isoformat(),"end":(begin+timedelta(hours=9)).isoformat()}]
                call('POST','/professional','expert',{"headline":"Synthetic Backend interviewer","experience_years":6,"expertise":["Backend"],
                    "professional_url":"https://example.com/synthetic-professional","evidence":"Synthetic professional evidence for a disposable browser acceptance workflow.","availability":windows})
                expert=mongo[database].users.find_one({"email":accounts['expert']['email']})
                call('POST',f"/professionals/{expert['_id']}/verification",'operator',{"status":"approved","note":"Synthetic manual verification evidence for the disposable acceptance workflow."})
                policy=call('POST','/pricing','operator',{"name":"Browser INR test policy","base_fee_minor":100000,
                    "company_fee_type":"fixed","company_fee_value":10000,"commission_type":"bps","commission_value":1000,
                    "company_tax_basis":"company_fee","tax_notes":"Synthetic assumptions only; no determination of actual tax treatment.","mode":"test"})
                invitation=call('POST',f"/openings/{opening['_id']}/candidates",'company',{"candidates":[{"name":"Browser Candidate","email":accounts['candidate']['email']} ]})['invitations'][0]
                call('POST',f"/invitations/{invitation['id']}/accept",'candidate',{"consent":True,"availability":windows})
                booking=call('GET',f"/bookings/{invitation['booking_id']}",'company')
                call('POST',f"/bookings/{booking['_id']}/assignment",'company',{"version":booking['version'],"interviewer_id":str(expert['_id']),
                    "start":(begin+timedelta(hours=1)).isoformat(),"end":(begin+timedelta(hours=1,minutes=30)).isoformat(),"meeting_url":"https://meet.example.com/synthetic-room"})
                accounts['fixture']={"origin":origin,"organization_id":org['_id'],"opening_id":opening['_id'],"booking_id":booking['_id'],"policy_id":policy['_id']}
                fixture.write_text(json.dumps(accounts))
                print(json.dumps({"origin":origin,"fixture":str(fixture),"booking_id":accounts['fixture']['booking_id']}),flush=True)
                try:
                    while True:
                        time.sleep(1)
                except KeyboardInterrupt:
                    return 0
        finally:
            import signal
            for process in reversed(processes):
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
            mongo.drop_database(database)
            mongo.close()
            print("Disposable recruitment UI database and services cleaned.", flush=True)


if __name__=="__main__":
    raise SystemExit(main())
