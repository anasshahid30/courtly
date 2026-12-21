from collections import defaultdict
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException

# In-memory storage of failed login attempt timestamps per email.
# Maps normalized lowercase email -> list of failure UTC datetimes.
#
# NOTE: This in-memory store resets whenever the server restarts and is
# not shared across multiple worker processes. A production system would
# store these attempt records in a persistent store or distributed cache
# such as Redis or PostgreSQL.
_failed_attempts: dict[str, list[datetime]] = defaultdict(list)
_login_attempts_by_ip: dict[str, list[datetime]] = defaultdict(list)
_registration_attempts_by_ip: dict[str, list[datetime]] = defaultdict(list)

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_WINDOW = timedelta(minutes=15)


def check_login_rate_limit(email: str, client_ip: str | None = None) -> None:
    """
    Checks if an email has accumulated 5 or more failed login attempts
    within the last 15 minutes. If so, raises HTTP 429.
    """
    normalized = email.lower().strip()
    now = datetime.now(UTC)
    cutoff = now - LOCKOUT_WINDOW

    # Filter out timestamps older than 15 minutes
    valid_attempts = [ts for ts in _failed_attempts[normalized] if ts > cutoff]
    _failed_attempts[normalized] = valid_attempts

    if len(valid_attempts) >= MAX_FAILED_ATTEMPTS:
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts. Please try again in 15 minutes.",
        )

    if client_ip:
        now = datetime.now(UTC)
        cutoff = now - LOCKOUT_WINDOW
        attempts = [ts for ts in _login_attempts_by_ip[client_ip] if ts > cutoff]
        if len(attempts) >= 50:
            raise HTTPException(status_code=429, detail="Too many login attempts from this network. Please try again later.")
        attempts.append(now)
        _login_attempts_by_ip[client_ip] = attempts


def check_registration_rate_limit(client_ip: str) -> None:
    now = datetime.now(UTC)
    cutoff = now - LOCKOUT_WINDOW
    attempts = [ts for ts in _registration_attempts_by_ip[client_ip] if ts > cutoff]
    if len(attempts) >= 10:
        raise HTTPException(status_code=429, detail="Too many registration attempts. Please try again later.")
    attempts.append(now)
    _registration_attempts_by_ip[client_ip] = attempts


def record_failed_login(email: str) -> None:
    """
    Records a failed login attempt timestamp for an email.
    """
    normalized = email.lower().strip()
    now = datetime.now(UTC)
    cutoff = now - LOCKOUT_WINDOW
    valid_attempts = [ts for ts in _failed_attempts[normalized] if ts > cutoff]
    valid_attempts.append(now)
    _failed_attempts[normalized] = valid_attempts


def reset_failed_logins(email: str) -> None:
    """
    Resets the failed login counter for an email upon a successful login.
    """
    normalized = email.lower().strip()
    _failed_attempts.pop(normalized, None)


_guest_creation_attempts: dict[str, list[datetime]] = defaultdict(list)
MAX_GUEST_CREATION_ATTEMPTS = 5
GUEST_LOCKOUT_WINDOW = timedelta(minutes=15)


def check_guest_rate_limit(ip: str) -> None:
    """
    Checks if an IP has created 5 or more guest sessions within 15 minutes.
    If so, raises HTTP 429.
    """
    now = datetime.now(UTC)
    cutoff = now - GUEST_LOCKOUT_WINDOW
    valid_attempts = [ts for ts in _guest_creation_attempts[ip] if ts > cutoff]
    _guest_creation_attempts[ip] = valid_attempts

    if len(valid_attempts) >= MAX_GUEST_CREATION_ATTEMPTS:
        raise HTTPException(
            status_code=429,
            detail="Too many guest session creation attempts. Please try again in 15 minutes.",
        )


def record_guest_creation(ip: str) -> None:
    """
    Records a guest session creation timestamp for an IP address.
    """
    now = datetime.now(UTC)
    cutoff = now - GUEST_LOCKOUT_WINDOW
    valid_attempts = [ts for ts in _guest_creation_attempts[ip] if ts > cutoff]
    valid_attempts.append(now)
    _guest_creation_attempts[ip] = valid_attempts


_rag_search_attempts: dict[int, list[datetime]] = defaultdict(list)
MAX_RAG_SEARCH_PER_MINUTE = 60
RAG_SEARCH_WINDOW = timedelta(minutes=1)


def check_rag_rate_limit(user_id: int) -> None:
    """
    Applies a reasonable per-minute rate limit to RAG search requests.
    Raises HTTP 429 if exceeded.
    """
    now = datetime.now(UTC)
    cutoff = now - RAG_SEARCH_WINDOW
    valid_attempts = [ts for ts in _rag_search_attempts[user_id] if ts > cutoff]
    if len(valid_attempts) >= MAX_RAG_SEARCH_PER_MINUTE:
        raise HTTPException(
            status_code=429,
            detail="Too many legal research queries. Please wait a moment and try again.",
        )
    valid_attempts.append(now)
    _rag_search_attempts[user_id] = valid_attempts


_expensive_request_attempts: dict[tuple[str, int], list[datetime]] = defaultdict(list)


def check_expensive_rate_limit(
    user_id: int,
    operation: str,
    *,
    limit: int,
    window: timedelta = timedelta(minutes=1),
) -> None:
    """Apply a bounded authenticated per-user rate to expensive AI/media work."""
    key = (operation, user_id)
    now = datetime.now(UTC)
    cutoff = now - window
    attempts = [timestamp for timestamp in _expensive_request_attempts[key] if timestamp > cutoff]
    if len(attempts) >= limit:
        raise HTTPException(
            status_code=429,
            detail=f"Too many {operation.replace('_', ' ')} requests. Please wait before trying again.",
            headers={"Retry-After": str(max(1, int(window.total_seconds())))},
        )
    attempts.append(now)
    _expensive_request_attempts[key] = attempts


def clear_all_rate_limits() -> None:
    """
    Clears all recorded rate limits. Useful for test cleanup.
    """
    _failed_attempts.clear()
    _login_attempts_by_ip.clear()
    _registration_attempts_by_ip.clear()
    _guest_creation_attempts.clear()
    _rag_search_attempts.clear()
    _expensive_request_attempts.clear()
