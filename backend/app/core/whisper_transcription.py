"""Lazy, process-local Faster-Whisper base.en transcription on CPU/INT8."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

MODEL_NAME = "base.en"
WHISPER_SAMPLE_RATE = 16_000
MAX_AUDIO_DURATION_SECONDS = 60.0

_model: Any | None = None
_model_load_error: Exception | None = None
_model_lock = threading.Lock()
_transcription_lock = threading.Lock()


class WhisperUnavailableError(RuntimeError):
    """The speech model could not be imported or loaded."""


class AudioDurationError(ValueError):
    """The submitted audio is empty or exceeds the supported duration."""


class NoSpeechDetectedError(ValueError):
    """The audio contained no recognizable English speech."""


class UnsupportedAudioContentError(ValueError):
    """The bytes are not one of the accepted audio containers."""


def detect_audio_format(audio_path: str | Path) -> str:
    """Map leading bytes to one FFmpeg demuxer, ignoring the client's name and media type.

    FFmpeg otherwise probes content itself, and formats such as ``ffconcat`` are scripts that
    open other local files. Only self-contained audio containers are ever selected here.
    """
    with open(audio_path, "rb") as handle:
        head = handle.read(16)
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "matroska"
    if head.startswith(b"OggS"):
        return "ogg"
    if head.startswith(b"fLaC"):
        return "flac"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head[4:8] == b"ftyp":
        return "mp4"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "mp3"
    raise UnsupportedAudioContentError("The upload is not a supported audio container.")


def _construct_model() -> Any:
    from faster_whisper import WhisperModel

    return WhisperModel(
        MODEL_NAME,
        device="cpu",
        compute_type="int8",
        cpu_threads=4,
        num_workers=1,
    )


def get_whisper_model() -> Any:
    """Load the model at most once per process and reuse it across requests."""
    global _model, _model_load_error
    if _model is not None:
        return _model
    if _model_load_error is not None:
        raise WhisperUnavailableError("Faster-Whisper base.en is unavailable.") from _model_load_error
    with _model_lock:
        if _model is not None:
            return _model
        if _model_load_error is not None:
            raise WhisperUnavailableError("Faster-Whisper base.en is unavailable.") from _model_load_error
        try:
            _model = _construct_model()
        except Exception as exc:
            _model_load_error = exc
            raise WhisperUnavailableError("Faster-Whisper base.en is unavailable.") from exc
    return _model


def _decode_audio(audio_path: str | Path) -> tuple[Any, float]:
    """Decode bounded mono 16 kHz audio without trusting container metadata.

    Chrome MediaRecorder WebM/Opus files can omit container.duration. Counting
    decoded samples works for those recordings and also rejects corrupt or
    audio-free containers before invoking the speech model. Passing the decoded
    array also avoids Faster-Whisper's path decoder using PyAV APIs that differ
    between the installed PyAV 19 and older releases.
    """
    try:
        import av
        import numpy as np

        with av.open(str(audio_path), format=detect_audio_format(audio_path)) as container:
            audio_stream = next((stream for stream in container.streams if stream.type == "audio"), None)
            if audio_stream is None:
                raise AudioDurationError("The recording contains no audio track.")

            decoded_seconds = 0.0
            waveform_parts = []
            resampler = av.AudioResampler(
                format="s16",
                layout="mono",
                rate=WHISPER_SAMPLE_RATE,
            )

            def collect_resampled(frames) -> None:
                for resampled in frames:
                    pcm = resampled.to_ndarray().reshape(-1)
                    if pcm.dtype == np.int16:
                        waveform_parts.append(pcm.astype(np.float32) / 32768.0)
                    elif np.issubdtype(pcm.dtype, np.integer):
                        maximum = float(max(abs(np.iinfo(pcm.dtype).min), np.iinfo(pcm.dtype).max))
                        waveform_parts.append(pcm.astype(np.float32) / maximum)
                    else:
                        waveform_parts.append(pcm.astype(np.float32, copy=False))

            for frame in container.decode(audio_stream):
                sample_rate = int(
                    getattr(frame, "sample_rate", 0)
                    or getattr(audio_stream.codec_context, "sample_rate", 0)
                    or 0
                )
                samples = int(getattr(frame, "samples", 0) or 0)
                if sample_rate <= 0 or samples <= 0:
                    continue
                decoded_seconds += samples / sample_rate
                if decoded_seconds > MAX_AUDIO_DURATION_SECONDS:
                    raise AudioDurationError("Recording exceeds the 60-second limit.")
                collect_resampled(resampler.resample(frame))

            collect_resampled(resampler.resample(None))

            if decoded_seconds <= 0 or not waveform_parts:
                raise AudioDurationError("The recording contains no decodable audio samples.")
            waveform = np.concatenate(waveform_parts)
            if waveform.size == 0:
                raise AudioDurationError("The recording contains no decodable audio samples.")
            return waveform, decoded_seconds
    except (AudioDurationError, UnsupportedAudioContentError):
        raise
    except ImportError as exc:
        raise WhisperUnavailableError("Faster-Whisper audio decoder is not installed.") from exc
    except Exception as exc:
        raise ValueError("The uploaded audio is corrupted or could not be decoded.") from exc


def _decode_audio_duration(audio_path: str | Path) -> float:
    """Return decoded duration (kept separate for focused format validation)."""
    return _decode_audio(audio_path)[1]


def transcribe_audio_path(
    audio_path: str | Path,
    initial_prompt: str | None = None,
) -> tuple[str, float]:
    """Transcribe an already validated temporary file and return text/duration."""
    waveform, duration = _decode_audio(audio_path)

    with _transcription_lock:
        model = get_whisper_model()
        segments, info = model.transcribe(
            waveform,
            language="en",
            beam_size=3,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=initial_prompt or None,
        )
        actual_duration = float(getattr(info, "duration", 0) or duration)
        if actual_duration <= 0:
            raise AudioDurationError("Audio duration could not be determined.")
        if actual_duration > MAX_AUDIO_DURATION_SECONDS:
            raise AudioDurationError("Audio must be 60 seconds or shorter.")
        text = "".join(segment.text for segment in segments).strip()

    if not text:
        raise NoSpeechDetectedError("No English speech was detected in the recording.")
    return text, actual_duration
