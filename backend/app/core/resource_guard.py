"""Process-local admission control for expensive AI and speech work.

In-flight work is bounded per account and per process, so a flood is refused quickly instead of
exhausting database connections and worker threads. Limits reset on restart and are not
shared between processes; a multi-worker deployment needs a shared store.
"""

from __future__ import annotations

import asyncio
import threading
from collections import Counter
from collections.abc import AsyncIterator

from fastapi import Depends, HTTPException

from app.core.config import settings
from app.deps import get_current_user
from app.models import User

_lock = threading.Lock()
_active_total: Counter[str] = Counter()
_active_by_user: Counter[tuple[str, int]] = Counter()
_evaluating: set[int] = set()
EVALUATION_WAIT_SECONDS = 300.0


def _acquire(kind: str, user_id: int, per_user: int, total: int) -> None:
    with _lock:
        if _active_by_user[(kind, user_id)] >= per_user:
            raise HTTPException(
                status_code=429,
                detail="Your previous request is still being processed. Please wait for it to finish.",
                headers={"Retry-After": "5"},
            )
        if _active_total[kind] >= total:
            raise HTTPException(
                status_code=503,
                detail="Courtly is handling many requests right now. Please try again shortly.",
                headers={"Retry-After": "10"},
            )
        _active_by_user[(kind, user_id)] += 1
        _active_total[kind] += 1


def _release(kind: str, user_id: int) -> None:
    with _lock:
        _active_total[kind] -= 1
        _active_by_user[(kind, user_id)] -= 1
        if _active_by_user[(kind, user_id)] <= 0:
            del _active_by_user[(kind, user_id)]


async def ai_slot(current_user: User = Depends(get_current_user)) -> AsyncIterator[None]:
    user_id = current_user.id
    _acquire("ai", user_id, settings.AI_MAX_CONCURRENT_PER_USER, settings.AI_MAX_CONCURRENT_TOTAL)
    try:
        yield
    finally:
        _release("ai", user_id)


async def transcription_slot(current_user: User = Depends(get_current_user)) -> AsyncIterator[None]:
    user_id = current_user.id
    _acquire("speech", user_id, 2, settings.TRANSCRIPTION_MAX_CONCURRENT_TOTAL)
    try:
        yield
    finally:
        _release("speech", user_id)


async def exclusive_evaluation(id: int, _user: User = Depends(get_current_user)) -> AsyncIterator[None]:
    """Serialise evaluations of one hearing; a duplicate waits, then reads the saved result."""
    deadline = asyncio.get_running_loop().time() + EVALUATION_WAIT_SECONDS
    while True:
        with _lock:
            if id not in _evaluating:
                _evaluating.add(id)
                break
        if asyncio.get_running_loop().time() >= deadline:
            raise HTTPException(status_code=409, detail="This hearing is already being evaluated. Please check its report shortly.")
        await asyncio.sleep(0.1)
    try:
        yield
    finally:
        with _lock:
            _evaluating.discard(id)
