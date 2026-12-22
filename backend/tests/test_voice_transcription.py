import uuid
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core import whisper_transcription
from app.db import SessionLocal
from app.main import app
from app.models import Session as SessionModel
from app.routes import voice
from app.seed import seed

client = TestClient(app)


def _authenticated_session():
    seed()
    email = f"voice-{uuid.uuid4().hex[:12]}@courtly.dev"
    password = "StrongPassword123!"
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Voice Student"},
    )
    assert registered.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    created = client.post(
        "/api/v1/sessions",
        headers=headers,
        json={"case_slug": "contract_breach_demo"},
    )
    assert created.status_code == 201
    return created.json()["id"], headers


def test_voice_route_is_authenticated_and_rejects_unsupported_audio_type(monkeypatch):
    session_id, headers = _authenticated_session()
    monkeypatch.setattr(
        "app.routes.voice.transcribe_audio_path",
        lambda _path: pytest.fail("Unsupported type must not invoke transcription."),
    )

    unauthorized = client.post(
        f"/api/v1/sessions/{session_id}/transcribe",
        content=b"not-an-audio-file",
        headers={"Content-Type": "application/json"},
    )
    unsupported = client.post(
        f"/api/v1/sessions/{session_id}/transcribe",
        content=b"not-an-audio-file",
        headers={**headers, "Content-Type": "application/json"},
    )

    assert unauthorized.status_code in {401, 403}
    assert unsupported.status_code == 415


def test_voice_transcription_returns_editable_text_and_deletes_temporary_audio(monkeypatch):
    session_id, headers = _authenticated_session()
    seen_paths = []

    def fake_transcribe(path, initial_prompt=None):
        seen_paths.append(Path(path))
        assert seen_paths[-1].exists()
        assert "Nova Systems Ltd" in initial_prompt
        assert "Elena Rostova" in initial_prompt
        return "Your Honour, the delivery arrived eighteen days late.", 2.75

    monkeypatch.setattr("app.routes.voice.transcribe_audio_path", fake_transcribe)
    response = client.post(
        f"/api/v1/sessions/{session_id}/transcribe",
        content=b"representative-webm-audio",
        headers={**headers, "Content-Type": "audio/webm;codecs=opus"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "text": "Your Honour, the delivery arrived eighteen days late.",
        "language": "en",
        "duration_seconds": 2.75,
    }
    assert len(seen_paths) == 1
    assert not seen_paths[0].exists()
    with SessionLocal() as db:
        assert db.get(SessionModel, session_id).status == "IN_PROGRESS"


def test_authenticated_onboarding_calibration_transcribes_without_creating_a_session(monkeypatch):
    seed()
    email = f"calibration-{uuid.uuid4().hex[:12]}@courtly.dev"
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Calibration Student"},
    )
    assert registered.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    with SessionLocal() as db:
        session_count_before = db.query(SessionModel).count()

    seen_paths = []

    def fake_transcribe(path, initial_prompt=None):
        seen_paths.append(Path(path))
        assert seen_paths[-1].exists()
        assert initial_prompt is None
        return "This is a microphone calibration sentence.", 3.2

    monkeypatch.setattr("app.routes.voice.transcribe_audio_path", fake_transcribe)
    unauthorized = client.post(
        "/api/v1/voice/calibrate",
        content=b"private-calibration-audio",
        headers={"Content-Type": "audio/webm"},
    )
    response = client.post(
        "/api/v1/voice/calibrate",
        content=b"private-calibration-audio",
        headers={**headers, "Content-Type": "audio/webm;codecs=opus"},
    )

    assert unauthorized.status_code in {401, 403}
    assert response.status_code == 200
    assert response.json()["text"] == "This is a microphone calibration sentence."
    assert response.json()["duration_seconds"] == 3.2
    assert len(seen_paths) == 1 and not seen_paths[0].exists()
    with SessionLocal() as db:
        assert db.query(SessionModel).count() == session_count_before


def test_voice_endpoint_rejects_audio_over_size_limit_before_transcription(monkeypatch):
    session_id, headers = _authenticated_session()
    monkeypatch.setattr(
        "app.routes.voice.transcribe_audio_path",
        lambda _path, _initial_prompt=None: pytest.fail("Oversized audio must not invoke transcription."),
    )

    response = client.post(
        f"/api/v1/sessions/{session_id}/transcribe",
        content=b"0" * (voice.MAX_AUDIO_BYTES + 1),
        headers={**headers, "Content-Type": "audio/webm"},
    )

    assert response.status_code == 413


def test_faster_whisper_model_loader_reuses_one_cpu_int8_base_en_instance(monkeypatch):
    monkeypatch.setattr(whisper_transcription, "_model", None)
    monkeypatch.setattr(whisper_transcription, "_model_load_error", None)
    calls = []
    fake_model = object()

    def construct():
        calls.append(whisper_transcription.MODEL_NAME)
        return fake_model

    monkeypatch.setattr(whisper_transcription, "_construct_model", construct)

    assert whisper_transcription.get_whisper_model() is fake_model
    assert whisper_transcription.get_whisper_model() is fake_model
    assert calls == ["base.en"]


def test_faster_whisper_configuration_is_english_cpu_int8():
    # Keep the required deployment mode explicit and regression protected.
    source = Path(whisper_transcription.__file__).read_text(encoding="utf-8")
    assert 'device="cpu"' in source
    assert 'compute_type="int8"' in source
    assert 'language="en"' in source


def test_transcription_rejects_overlong_audio_before_model_inference(monkeypatch, tmp_path):
    class FakeFrame:
        sample_rate = 16_000
        samples = 16_000

        @staticmethod
        def to_ndarray():
            return np.zeros((1, 16_000), dtype=np.int16)

    class FakeStream:
        type = "audio"

    class FakeContainer:
        duration = None

        def __init__(self):
            self.streams = [FakeStream()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def decode(self, _stream):
            for _ in range(int(whisper_transcription.MAX_AUDIO_DURATION_SECONDS) + 1):
                yield FakeFrame()

    class FakeResampler:
        def resample(self, frame):
            return [] if frame is None else [frame]

    class FakeAv:
        @staticmethod
        def AudioResampler(**_kwargs):
            return FakeResampler()

        @staticmethod
        def open(_path, **_kwargs):
            return FakeContainer()

    monkeypatch.setitem(__import__("sys").modules, "av", FakeAv)
    monkeypatch.setattr(
        whisper_transcription,
        "get_whisper_model",
        lambda: pytest.fail("Overlong audio must be rejected before model inference."),
    )
    audio_path = tmp_path / "long.webm"
    audio_path.write_bytes(b"\x1a\x45\xdf\xa3" b"audio")

    with pytest.raises(whisper_transcription.AudioDurationError):
        whisper_transcription.transcribe_audio_path(audio_path)


def test_transcription_decodes_valid_audio_when_container_duration_is_missing(monkeypatch, tmp_path):
    class FakeFrame:
        samples = 16_000
        sample_rate = 16_000

        @staticmethod
        def to_ndarray():
            return np.zeros((1, 16_000), dtype=np.int16)

    class FakeStream:
        type = "audio"

    class FakeContainer:
        duration = None

        def __init__(self):
            self.streams = [FakeStream()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def decode(self, stream):
            assert stream is self.streams[0]
            yield FakeFrame()

    class FakeResampler:
        def resample(self, frame):
            return [] if frame is None else [frame]

    class FakeAv:
        @staticmethod
        def AudioResampler(**_kwargs):
            return FakeResampler()

        @staticmethod
        def open(_path, **_kwargs):
            return FakeContainer()

    class FakeSegment:
        text = " Your Honour, the delivery was late."

    class FakeInfo:
        duration = None

    class FakeModel:
        called = False

        def transcribe(self, audio, **kwargs):
            self.called = True
            assert audio.dtype == np.float32
            assert audio.size == 16_000
            assert kwargs["language"] == "en"
            assert kwargs["initial_prompt"] is None
            return iter([FakeSegment()]), FakeInfo()

    fake_model = FakeModel()
    monkeypatch.setitem(__import__("sys").modules, "av", FakeAv)
    monkeypatch.setattr(whisper_transcription, "get_whisper_model", lambda: fake_model)
    audio_path = tmp_path / "browser.webm"
    audio_path.write_bytes(b"\x1a\x45\xdf\xa3" b"valid decoded audio payload")

    text, duration = whisper_transcription.transcribe_audio_path(audio_path)

    assert text == "Your Honour, the delivery was late."
    assert duration == 1.0
    assert fake_model.called


def test_transcription_rejects_decoded_audio_over_limit_without_metadata(monkeypatch, tmp_path):
    class FakeFrame:
        sample_rate = 16_000
        samples = 16_000

        @staticmethod
        def to_ndarray():
            return np.zeros((1, 16_000), dtype=np.int16)

    class FakeStream:
        type = "audio"

    class FakeContainer:
        duration = None

        def __init__(self):
            self.streams = [FakeStream()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def decode(self, _stream):
            for _ in range(int(whisper_transcription.MAX_AUDIO_DURATION_SECONDS) + 1):
                yield FakeFrame()

    class FakeResampler:
        def resample(self, frame):
            return [] if frame is None else [frame]

    class FakeAv:
        @staticmethod
        def AudioResampler(**_kwargs):
            return FakeResampler()

        @staticmethod
        def open(_path, **_kwargs):
            return FakeContainer()

    monkeypatch.setitem(__import__("sys").modules, "av", FakeAv)
    monkeypatch.setattr(
        whisper_transcription,
        "get_whisper_model",
        lambda: pytest.fail("Overlong audio must be rejected before model inference."),
    )
    audio_path = tmp_path / "long.webm"
    audio_path.write_bytes(b"\x1a\x45\xdf\xa3" b"audio")

    with pytest.raises(whisper_transcription.AudioDurationError, match="60-second limit"):
        whisper_transcription.transcribe_audio_path(audio_path)


def test_transcription_rejects_audio_container_with_no_decoded_samples(monkeypatch, tmp_path):
    class FakeStream:
        type = "audio"

    class FakeContainer:
        def __init__(self):
            self.streams = [FakeStream()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        @staticmethod
        def decode(_stream):
            return iter(())

    class FakeResampler:
        @staticmethod
        def resample(_frame):
            return []

    class FakeAv:
        @staticmethod
        def AudioResampler(**_kwargs):
            return FakeResampler()

        @staticmethod
        def open(_path, **_kwargs):
            return FakeContainer()

    monkeypatch.setitem(__import__("sys").modules, "av", FakeAv)
    audio_path = tmp_path / "empty.webm"
    audio_path.write_bytes(b"\x1a\x45\xdf\xa3" b"container without audio samples")

    with pytest.raises(whisper_transcription.AudioDurationError, match="no decodable audio"):
        whisper_transcription._decode_audio(audio_path)


def test_transcription_reports_corrupt_container_as_decode_error(monkeypatch, tmp_path):
    class FakeAv:
        @staticmethod
        def open(_path, **_kwargs):
            raise RuntimeError("invalid container")

    monkeypatch.setitem(__import__("sys").modules, "av", FakeAv)
    audio_path = tmp_path / "corrupt.webm"
    audio_path.write_bytes(b"\x1a\x45\xdf\xa3" b"not a media container")

    with pytest.raises(ValueError, match="corrupted or could not be decoded"):
        whisper_transcription._decode_audio(audio_path)
