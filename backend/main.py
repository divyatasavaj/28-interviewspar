"""Supported API: one authentication system, resume pipeline, and interview lifecycle."""

import asyncio
import os
import logging
from uuid import uuid4
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from time import monotonic
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError
from app.database import init_db, client, db
from app.auth import decode_token
from bson import ObjectId
from app.reminders import reminder_loop
from app.body_limit import BodyLimitMiddleware
from app.routes.account_email import router as account_email
from app.routes.auth import router as auth
from app.routes.resume import router as resume
from app.routes.resume_assessment import router as assessments
from app.routes.interview_flow import router as interview
from app.routes.demo import router as demo
from app.routes.code import router as code
from app.routes.tts import router as tts
from app.routes.preparation import router as preparation
from app.routes.recruitment import router as recruitment
from app.recruitment.interviews import router as recruitment_interviews
from app.recruitment.finance import router as recruitment_finance
from app.routes.recruitment_scheduling import router as recruitment_scheduling
from app.routes.recruitment_templates import router as recruitment_templates
from app.recruitment.notifications import router as recruitment_notifications, notification_loop
from app.recruitment.quality import router as recruitment_quality
from app.recruitment.partnerships import router as recruitment_partnerships
from app.recruitment.opportunities import router as recruitment_opportunities
from app.recruitment.organization_flows import router as recruitment_organization_flows
from app.routes.policies import router as policies
from app.routes.deployment_jobs import router as deployment_jobs


@asynccontextmanager
async def lifespan(app):
    init_db()
    workers = []
    if os.getenv("BACKGROUND_JOBS_ENABLED", "true").lower() in {"true", "1", "yes", "on"}:
        workers = [
            asyncio.create_task(reminder_loop(db)),
            asyncio.create_task(notification_loop(db)),
        ]
    try:
        yield
    finally:
        for worker in workers:
            worker.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
        client.close()


from app.recruitment import release_flows, workflow_updates
from app.routes.account_security import router as account_security
from app.routes.account_erasure import router as account_erasure
from app.operations import router as operations, record_response

app = FastAPI(title="InterviewSpar API", version="2.0", lifespan=lifespan)
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "CLIENT_ORIGIN", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Data-Consent"],
)
for router in [auth, account_email, resume, assessments, interview, demo, code, tts, preparation, recruitment, recruitment_interviews, recruitment_finance,
               recruitment_scheduling, recruitment_templates, recruitment_notifications, recruitment_quality,
               recruitment_partnerships, recruitment_opportunities, recruitment_organization_flows, release_flows.router, workflow_updates.router, account_security, account_erasure, operations, policies, deployment_jobs]:
    app.include_router(router, prefix="/api")

# Bounded process-local protection; production ingress should also enforce limits.
requests = defaultdict(deque)


@app.middleware("http")
async def protect_requests(request: Request, call_next):
    if request.method == "OPTIONS":
        return await call_next(request)
    try:
        size = int(request.headers.get("content-length", "0"))
    except ValueError:
        return JSONResponse({"detail": "Invalid content length."}, status_code=400)
    if size > 11 * 1024 * 1024:
        return JSONResponse({"detail": "Request exceeds 11 MB."}, status_code=413)
    if (
        request.url.path == "/api/resume/upload"
        and request.method == "POST"
        and request.headers.get("x-data-consent") != "true"
    ):
        return JSONResponse(
            {"detail": "Consent to save your resume is required."}, status_code=400
        )
    identity = (
        request.client.host if request.client else "local",
        (
            "auth"
            if request.method == "POST"
            and request.url.path
            in {"/api/auth/signup", "/api/auth/login", "/api/auth/change-password",
                "/api/auth/security/enroll", "/api/auth/security/confirm", "/api/auth/security/verify", "/api/auth/security/disable", "/api/auth/security/recovery-codes",
                "/api/auth/forgot-password", "/api/auth/reset-password",
                "/api/auth/verify-email", "/api/auth/verification-email"}
            else "api"
        ),
    )
    # People sharing college/company Wi-Fi retain independent API budgets.
    # Credentials stay IP-limited; only signed access-token subjects get a user bucket.
    aggregate_identity = None
    authorization = request.headers.get("authorization", "")
    if identity[1] == "api" and authorization.startswith("Bearer "):
        claims = decode_token(authorization[7:])
        if claims and claims.get("purpose", "access") == "access" and ObjectId.is_valid(claims.get("sub", "")):
            aggregate_identity = (identity[0], "authenticated_ingress")
            identity = ("user:"+claims["sub"], "api")
    current = monotonic()
    if len(requests) > 10000:
        for key in list(requests):
            if not requests[key] or requests[key][-1] < current - 60:
                del requests[key]
        if len(requests) > 10000:
            return JSONResponse(
                {"detail": "Server busy. Please retry."}, status_code=429
            )
    if aggregate_identity:
        aggregate = requests[aggregate_identity]
        while aggregate and aggregate[0] < current - 60:
            aggregate.popleft()
        if len(aggregate) >= 600:
            return JSONResponse({"detail": "This network is busy. Please retry shortly."}, status_code=429, headers={"Retry-After": "60"})
        aggregate.append(current)
    queue = requests[identity]
    while queue and queue[0] < current - 60:
        queue.popleft()
    limit = 30 if identity[1] == "auth" else 120
    if len(queue) >= limit:
        return JSONResponse(
            {"detail": "Too many requests. Please retry shortly."},
            status_code=429,
            headers={"Retry-After": "60"},
        )
    queue.append(current)
    request_id = uuid4().hex
    try:
        response = await call_next(request)
    except Exception as error:
        logging.getLogger("app.operations").error("request_failed id=%s method=%s route=%s type=%s", request_id, request.method,
            getattr(request.scope.get("route"), "path", "unmatched"), type(error).__name__)
        response = JSONResponse({"detail": "Something went wrong. Please retry or contact support with the request reference.", "request_id": request_id}, status_code=500)
    elapsed = monotonic()-current
    record_response(response.status_code, elapsed)
    if elapsed > 2 or response.status_code >= 500:
        logging.getLogger("app.operations").warning("request_completed id=%s method=%s route=%s status=%s elapsed_ms=%s", request_id, request.method,
            getattr(request.scope.get("route"), "path", "unmatched"), response.status_code, int(elapsed*1000))
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(PyMongoError)
async def database_error(request, exc):
    return JSONResponse(
        {"detail": "Database temporarily unavailable."}, status_code=503
    )


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "2.0"}
