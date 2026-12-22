"""Structured security audit events (JSON lines) with rotation and no sensitive content.

Callers pass identifiers and short codes only. Passwords, tokens, cookies, consultation text and
transcripts must never be passed here. JSON encoding escapes control characters, so user-supplied
values cannot forge additional log records.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from app.core.config import settings

MAX_LOG_BYTES = 5 * 1024 * 1024
LOG_BACKUPS = 10
_FORBIDDEN_FIELDS = re.compile(r"password|token|cookie|secret|csrf|transcript|question|answer|email$", re.IGNORECASE)
_CERTIFICATE_CODE = re.compile(r"(/certificates/)(?!me$|claim$)[^/]+")

request_context: ContextVar[dict[str, Any] | None] = ContextVar("courtly_request_context", default=None)
_logger = logging.getLogger("courtly.security")


def _configure() -> None:
    _logger.setLevel(logging.INFO)
    if _logger.handlers or not settings.SECURITY_AUDIT_LOG_PATH.strip():
        return
    try:
        path = Path(settings.SECURITY_AUDIT_LOG_PATH).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            path, maxBytes=MAX_LOG_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8", delay=True
        )
    except OSError:
        # Unavailable log storage must not stop hearings; events still reach the process log.
        logging.getLogger(__name__).warning("Security audit log file is unavailable; using the process log.")
        return
    handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(handler)
    _logger.propagate = False


def begin_request(method: str, path: str, ip: str) -> dict[str, Any]:
    """Create the per-request context used for correlation; ids are never client-supplied."""
    context = {
        "request_id": uuid.uuid4().hex,
        "method": method,
        "path": _CERTIFICATE_CODE.sub(r"\1[code]", path)[:200],
        "ip": ip,
    }
    request_context.set(context)
    return context


def set_actor(user_id: int, role: str) -> None:
    context = request_context.get()
    if context is not None:
        context["actor_id"] = user_id
        context["actor_role"] = role


def account_reference(email: str) -> str:
    """Keyed pseudonym that correlates attempts on one account without logging its address."""
    return hmac.new(
        settings.JWT_SECRET.encode(), b"courtly-audit-v1:" + email.lower().strip().encode(), hashlib.sha256
    ).hexdigest()[:16]


def audit_event(event: str, outcome: str, **fields: Any) -> None:
    unsafe = [name for name in fields if _FORBIDDEN_FIELDS.search(name)]
    if unsafe:
        raise ValueError(f"Sensitive audit fields are not permitted: {unsafe}")
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "event": event,
        "outcome": outcome,
        **(request_context.get() or {}),
        **{name: value[:200] if isinstance(value, str) else value for name, value in fields.items()},
    }
    _logger.info(json.dumps(record, ensure_ascii=True, default=str))


_configure()
