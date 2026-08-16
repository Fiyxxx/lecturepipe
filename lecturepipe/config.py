import os
from dataclasses import dataclass

from dotenv import load_dotenv


class ConfigError(Exception):
    pass


@dataclass
class Config:
    llm_provider: str
    llm_api_key: str
    llm_model: str
    whisper_provider: str
    whisper_api_key: str
    cookies_path: str
    panopto_base_url: str
    pip_mask_roi: tuple[int, int, int, int] | None
    dirty_threshold: int
    settle_threshold: int
    settle_frames: int
    sample_interval_s: float
    dirty_timeout_s: float


_REQUIRED = ["LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL", "WHISPER_PROVIDER", "WHISPER_API_KEY"]


def _parse_roi(raw: str | None) -> tuple[int, int, int, int] | None:
    if not raw:
        return None
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise ConfigError(f"PIP_MASK_ROI must be 'x,y,w,h', got: {raw!r}")
    try:
        x, y, w, h = (int(p) for p in parts)
    except ValueError as e:
        raise ConfigError(f"PIP_MASK_ROI must be integers, got: {raw!r}") from e
    return (x, y, w, h)


def load_config(env_path: str | None = None) -> Config:
    load_dotenv(env_path, override=False)

    missing = [name for name in _REQUIRED if not os.environ.get(name)]
    if missing:
        raise ConfigError(f"missing required env vars: {', '.join(missing)}")

    return Config(
        llm_provider=os.environ["LLM_PROVIDER"],
        llm_api_key=os.environ["LLM_API_KEY"],
        llm_model=os.environ["LLM_MODEL"],
        whisper_provider=os.environ["WHISPER_PROVIDER"],
        whisper_api_key=os.environ["WHISPER_API_KEY"],
        cookies_path=os.environ.get("COOKIES_PATH", "cookies.txt"),
        panopto_base_url=os.environ.get("PANOPTO_BASE_URL", ""),
        pip_mask_roi=_parse_roi(os.environ.get("PIP_MASK_ROI")),
        dirty_threshold=int(os.environ.get("DIRTY_THRESHOLD", "10")),
        settle_threshold=int(os.environ.get("SETTLE_THRESHOLD", "3")),
        settle_frames=int(os.environ.get("SETTLE_FRAMES", "3")),
        sample_interval_s=float(os.environ.get("SAMPLE_INTERVAL_S", "2.0")),
        dirty_timeout_s=float(os.environ.get("DIRTY_TIMEOUT_S", "25.0")),
    )
