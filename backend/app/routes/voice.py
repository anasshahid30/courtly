"""Authenticated, ephemeral audio-to-text endpoint for courtroom arguments."""

from __future__ import annotations

import json
import logging
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session as DbSession
from starlette.concurrency import run_in_threadpool

from app.core.audit import audit_event
from app.core.rate_limit import check_expensive_rate_limit
from app.core.resource_guard import transcription_slot
from app.core.whisper_transcription import (
    AudioDurationError,
    NoSpeechDetectedError,
    UnsupportedAudioContentError,
    WhisperUnavailableError,
    transcribe_audio_path,
)
from app.db import get_db
from app.deps import get_current_user, get_verified_session
from app.models import Case, User
from app.models import Session as SessionModel

logger = logging.getLogger(__name__)
router = APIRouter(tags=["voice"])

MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_AUDIO_DURATION_SECONDS = 60.0
SUPPORTED_AUDIO_TYPES = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/flac": ".flac",
}


def _case_vocabulary_prompt(db: DbSession, case_slug: str) -> str:
    """Give Whisper a small vocabulary hint without changing its returned words."""
    terms = [
        "Your Honour", "claimant", "defendant", "counsel", "contract", "breach",
        "delivery", "deadline", "evidence", "exhibit", "witness", "damages",
        "causation", "notice", "liability", "mitigation",
    ]
    case = db.query(Case).filter(Case.slug == case_slug).first()
    names: list[str] = []
    if case:
        try:
            dossier = json.loads(case.case_json) if isinstance(case.case_json, str) else case.case_json
        except (json.JSONDecodeError, TypeError):
            dossier = {}
        if isinstance(dossier, dict):
            for group in ("parties", "witnesses"):
                for item in dossier.get(group, []):
                    if isinstance(item, dict) and isinstance(item.get("name"), str):
                        name = item["name"].strip()
                        if name and name not in names:
                            names.append(name)
    vocabulary = ", ".join([*terms, *names[:5]])
    return f"Courtroom legal submission vocabulary: {vocabulary}."


class AudioTranscriptionOut(BaseModel):
    text: str
    language: str
    duration_seconds: float


async def _transcribe_request(
    request: Request,
    *,
    initial_prompt: str | None,
    operation_label: str,
) -> dict[str, Any]:
    """Decode a bounded upload and always remove its temporary file."""
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    suffix = SUPPORTED_AUDIO_TYPES.get(media_type)
    if suffix is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported recording format. Record audio as WebM, Ogg, MP4, WAV, MP3, or FLAC.",
        )

    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_AUDIO_BYTES:
                raise HTTPException(status_code=413, detail="Recording exceeds the 10 MB limit.")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid audio content length.") from None

    audio = bytearray()
    async for block in request.stream():
        audio.extend(block)
        if len(audio) > MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="Recording exceeds the 10 MB limit.")
    if not audio:
        raise HTTPException(status_code=422, detail="The recording is empty. Record a short argument and try again.")

    path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(prefix="courtly-voice-", suffix=suffix, delete=False) as temporary:
            path = temporary.name
            temporary.write(audio)
        del audio

        text, duration = await run_in_threadpool(transcribe_audio_path, path, initial_prompt)
        if not text.strip():
            raise NoSpeechDetectedError("No English speech was detected in the recording.")
        return {
            "text": text,
            "language": "en",
            "duration_seconds": min(float(duration), MAX_AUDIO_DURATION_SECONDS),
        }
    except UnsupportedAudioContentError as exc:
        audit_event("upload_validation", "rejected", reason="audio_content_mismatch")
        raise HTTPException(status_code=415, detail="The upload is not a supported audio recording.") from exc
    except AudioDurationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except NoSpeechDetectedError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except WhisperUnavailableError as exc:
        logger.warning("Courtly speech transcription unavailable: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Speech transcription is unavailable. Install Faster-Whisper and download the base.en model, then restart Courtly.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="The recording could not be decoded. Try recording again.") from exc
    except Exception as exc:
        logger.exception("Courtly speech transcription failed during %s", operation_label)
        raise HTTPException(status_code=502, detail="The recording could not be transcribed. No audio was retained.") from exc
    finally:
        if path is not None:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                logger.exception("Could not remove temporary Courtly audio file during %s", operation_label)


@router.post(
    "/api/v1/sessions/{session_id}/transcribe",
    response_model=AudioTranscriptionOut,
    dependencies=[Depends(transcription_slot)],
)
async def transcribe_courtroom_audio(
    session_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Transcribe one short English recording; uploaded audio is always deleted."""
    session: SessionModel = get_verified_session(session_id, current_user, db)
    check_expensive_rate_limit(current_user.id, "transcription", limit=30)
    if session.status != "IN_PROGRESS":
        raise HTTPException(status_code=409, detail="This courtroom session is no longer accepting submissions.")

    initial_prompt = _case_vocabulary_prompt(db, session.case_slug)
    return await _transcribe_request(
        request,
        initial_prompt=initial_prompt,
        operation_label=f"session {session_id}",
    )


@router.post(
    "/api/v1/voice/calibrate", response_model=AudioTranscriptionOut, dependencies=[Depends(transcription_slot)]
)
async def transcribe_calibration_audio(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Transcribe an authenticated onboarding sample without creating a hearing or saving progress."""
    check_expensive_rate_limit(current_user.id, "transcription", limit=30)
    return await _transcribe_request(
        request,
        initial_prompt=None,
        operation_label=f"user {current_user.id} microphone calibration",
    )
