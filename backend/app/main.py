from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import models  # noqa: F401 (registers tables)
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


class RequestBodyLimitMiddleware:
    """Bound request memory before JSON or upload parsers consume the body."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_REQUEST_BODY_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        raw_length = headers.get(b"content-length")
        if raw_length:
            try:
                content_length = int(raw_length)
            except ValueError:
                response = JSONResponse({"detail": "Invalid content length."}, status_code=400)
                await response(scope, receive, send)
                return
            if content_length < 0 or content_length > self.max_bytes:
                response = JSONResponse({"detail": "Request body exceeds the 12 MB limit."}, status_code=413)
                await response(scope, receive, send)
                return

        messages: list[Message] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            messages.append(message)
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > self.max_bytes:
                    response = JSONResponse({"detail": "Request body exceeds the 12 MB limit."}, status_code=413)
                    await response(scope, receive, send)
                    return
                if not message.get("more_body", False):
                    break

        async def replay_receive() -> Message:
            if messages:
                return messages.pop(0)
            return await receive()

        await self.app(scope, replay_receive, send)


app = FastAPI(title="Courtly API")

# Added before CORS so CORS can attach trusted-origin headers to 413 responses.
app.add_middleware(RequestBodyLimitMiddleware, max_bytes=MAX_REQUEST_BODY_BYTES)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
    if settings.COURTLY_ENV.strip().lower() == "production" and settings.SESSION_COOKIE_SECURE:
        response.headers["Strict-Transport-Security"] = "max-age=15552000"
    return response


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
