import subprocess
from typing import Protocol

import openai

from lecturepipe.config import Config, ConfigError


class AudioExtractionError(Exception):
    pass


def extract_audio(video_path: str, out_path: str) -> str:
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        out_path,
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        raise AudioExtractionError(f"ffmpeg failed extracting audio: {e}") from e
    return out_path


class WhisperClient(Protocol):
    def transcribe(self, audio_path: str) -> list[dict]:
        ...


class OpenAIWhisperClient:
    def __init__(self, api_key: str, client=None):
        self._client = client or openai.OpenAI(api_key=api_key)

    def transcribe(self, audio_path: str) -> list[dict]:
        with open(audio_path, "rb") as f:
            response = self._client.audio.transcriptions.create(
                model="whisper-1", file=f, response_format="verbose_json",
            )
        return [
            {"start": seg.start, "end": seg.end, "text": seg.text}
            for seg in response.segments
        ]


def get_whisper_client(config: Config) -> WhisperClient:
    if config.whisper_provider == "openai":
        return OpenAIWhisperClient(config.whisper_api_key)
    raise ConfigError(f"whisper provider '{config.whisper_provider}' is not implemented")
