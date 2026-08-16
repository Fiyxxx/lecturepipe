import subprocess
from types import SimpleNamespace

import pytest

from lecturepipe.config import Config
from lecturepipe.audio.transcribe import (
    AudioExtractionError,
    OpenAIWhisperClient,
    extract_audio,
    get_whisper_client,
)


def _cfg(**overrides):
    base = dict(
        llm_provider="anthropic", llm_api_key="x", llm_model="x",
        whisper_provider="openai", whisper_api_key="x",
        cookies_path="cookies.txt", panopto_base_url="",
        pip_mask_roi=None, dirty_threshold=10, settle_threshold=3,
        settle_frames=3, sample_interval_s=2.0, dirty_timeout_s=10.0,
    )
    base.update(overrides)
    return Config(**base)


def test_extract_audio_success(tmp_path, monkeypatch):
    out_path = str(tmp_path / "audio.wav")

    def fake_run(cmd, check, capture_output):
        with open(out_path, "wb") as f:
            f.write(b"fake-wav")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = extract_audio(str(tmp_path / "video.mp4"), out_path)
    assert result == out_path
    assert (tmp_path / "audio.wav").exists()


def test_extract_audio_failure_raises(tmp_path, monkeypatch):
    def fake_run(cmd, check, capture_output):
        raise subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(AudioExtractionError):
        extract_audio(str(tmp_path / "video.mp4"), str(tmp_path / "audio.wav"))


class _FakeSegment:
    def __init__(self, start, end, text):
        self.start = start
        self.end = end
        self.text = text


class _FakeTranscriptions:
    def create(self, model, file, response_format):
        return SimpleNamespace(segments=[_FakeSegment(0.0, 1.5, "hello"), _FakeSegment(1.5, 3.0, "world")])


class _FakeAudio:
    def __init__(self):
        self.transcriptions = _FakeTranscriptions()


class _FakeOpenAIClient:
    def __init__(self):
        self.audio = _FakeAudio()


def test_openai_whisper_client_transcribe(tmp_path):
    audio_path = tmp_path / "audio.wav"
    audio_path.write_bytes(b"fake")
    client = OpenAIWhisperClient(api_key="x", client=_FakeOpenAIClient())
    segments = client.transcribe(str(audio_path))
    assert segments == [
        {"start": 0.0, "end": 1.5, "text": "hello"},
        {"start": 1.5, "end": 3.0, "text": "world"},
    ]


def test_get_whisper_client_openai_returns_client():
    client = get_whisper_client(_cfg())
    assert isinstance(client, OpenAIWhisperClient)


def test_get_whisper_client_unknown_provider_raises():
    from lecturepipe.config import ConfigError
    with pytest.raises(ConfigError):
        get_whisper_client(_cfg(whisper_provider="groq"))
