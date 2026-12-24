import asyncio
from typing import ClassVar

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import models  # noqa: F401 (registers tables)
from app.core.audit import audit_event, begin_request
from app.core.auth_sessions import CSRF_HEADER_NAME
from app.core.client_ip import client_ip
from app.core.config import settings
from app.db import (
    Base,
    engine,
    ensure_certificate_user_integrity,
    ensure_objection_integrity,
    ensure_session_assessment_feedback,
    ensure_session_assessment_metadata,
    ensure_session_score_integrity,
    ensure_session_student_role,
    ensure_turn_generation_source,
    ensure_turn_sequence_integrity,
)
from app.routes.admin import router as admin_router
from app.routes.auth import router as auth_router
from app.routes.certificates import router as certificates_router
from app.routes.client_consultation import router as client_consultation_router
from app.routes.domains import router as domains_router
from app.routes.rag import router as rag_router
from app.routes.sessions import router as sessions_router
from app.routes.simulations import router as simulations_router
from app.routes.subscriptions import router as subscriptions_router
from app.routes.trial import router as trial_router
from app.routes.voice import router as voice_router
from app.seed import seed

Base.metadata.create_all(bind=engine)
ensure_turn_sequence_integrity(engine)
ensure_turn_generation_source(engine)
ensure_objection_integrity(engine)
ensure_session_score_integrity(engine)
ensure_session_assessment_feedback(engine)
ensure_session_assessment_metadata(engine)
ensure_session_student_role(engine)
ensure_certificate_user_integrity(engine)
seed()

MAX_REQUEST_BODY_BYTES = 12 * 1024 * 1024
MAX_JSON_BODY_BYTES = 1024 * 1024
BODY_RECEIVE_TIMEOUT_SECONDS = 30.0


def request_body_limit(path: str) -> int:
    """Only audio and administrator ingestion need large bodies; other routes accept small JSON."""
    if path.endswith(("/transcribe", "/voice/calibrate")) or path.startswith("/api/v1/rag/admin/"):
        return MAX_REQUEST_BODY_BYTES
    return MAX_JSON_BODY_BYTES


class RequestAuditMiddleware:
    """Assign a correlation id and record refused or failed requests without their content."""

    EVENTS: ClassVar[dict[int, str]] = {
        400: "request_rejected", 401: "authentication_required", 403: "authorization_failure",
        413: "oversized_request", 415: "unsupported_upload", 429: "rate_limit", 503: "capacity_limit",
    }

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        context = begin_request(scope["method"], scope["path"], client_ip(Request(scope)))

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), (b"x-request-id", context["request_id"].encode())]
                event = self.EVENTS.get(message["status"])
                if event:
                    audit_event(event, "denied", status=message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception as exc:
            audit_event("unhandled_error", "error", error_type=type(exc).__name__)
            raise


class RequestBodyLimitMiddleware:
    """Bound request memory before JSON or upload parsers consume the body."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        max_bytes = request_body_limit(scope["path"])
        too_large = {"detail": f"Request body exceeds the {max_bytes // (1024 * 1024)} MB limit."}
        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        raw_length = headers.get(b"content-length")
        if raw_length:
            try:
                content_length = int(raw_length)
            except ValueError:
                response = JSONResponse({"detail": "Invalid content length."}, status_code=400)
                await response(scope, receive, send)
                return
            if content_length < 0 or content_length > max_bytes:
                response = JSONResponse(too_large, status_code=413)
                await response(scope, receive, send)
                return

        messages: list[Message] = []
        total = 0
        while True:
            try:
                message = await asyncio.wait_for(receive(), BODY_RECEIVE_TIMEOUT_SECONDS)
            except TimeoutError:
                response = JSONResponse({"detail": "The request body was not received in time."}, status_code=408)
                await response(scope, receive, send)
                return
            if message["type"] == "http.disconnect":
                return
            messages.append(message)
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > max_bytes:
                    response = JSONResponse(too_large, status_code=413)
                    await response(scope, receive, send)
                    return
                if not message.get("more_body", False):
                    break

        async def replay_receive() -> Message:
            if messages:
                return messages.pop(0)
            return await receive()

        await self.app(scope, replay_receive, send)


# Interactive documentation maps the whole API, so production does not publish it.
_docs = {"docs_url": None, "redoc_url": None, "openapi_url": None} if settings.is_production else {}
app = FastAPI(title="Courtly API", **_docs)


@app.exception_handler(RequestValidationError)
async def sanitized_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Describe the invalid field without echoing its value, which may be a password.

    Malformed request payloads (wrong types, missing/extra fields, unparseable
    bodies, object-injection values such as {"email": {"$ne": null}}) return a
    consistent HTTP 400 with a safe field-level contract and never the submitted
    value. Semantically invalid but well-formed input continues to raise an
    explicit HTTPException with its own status (for example 422 or 409).
    """
    errors = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
    audit_event("validation_failure", "rejected", fields=[".".join(map(str, e["loc"]))[:80] for e in errors[:10]])
    return JSONResponse({"detail": errors}, status_code=400)


# Added before CORS so CORS can attach trusted-origin headers to 413 responses.
app.add_middleware(RequestBodyLimitMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Accept", "Authorization", "Content-Type", CSRF_HEADER_NAME],
)


@app.middleware("http")
async def apply_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/v1/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    if request.url.path not in {"/docs", "/redoc", "/docs/oauth2-redirect"}:
        # JSON responses never load content; the development-only docs page needs its assets.
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if settings.is_production and settings.SESSION_COOKIE_SECURE:
        response.headers["Strict-Transport-Security"] = "max-age=15552000"
    return response


# Outermost last: audit every request, then refuse unknown Host values.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts, www_redirect=False)
app.add_middleware(RequestAuditMiddleware)

app.include_router(domains_router)
app.include_router(auth_router)
app.include_router(simulations_router)
app.include_router(sessions_router)
app.include_router(subscriptions_router)
app.include_router(certificates_router)
app.include_router(client_consultation_router)
app.include_router(admin_router)
app.include_router(trial_router)
app.include_router(voice_router)
app.include_router(rag_router)


@app.get("/")
def root():
    return {
        "name": "Courtly API",
        "status": "ok",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/v1/health",
    }


@app.get("/health")
@app.get("/api/v1/health")
def health():
    return {"status": "ok"}
