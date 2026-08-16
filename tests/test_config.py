import pytest
from lecturepipe.config import load_config, ConfigError, Config

REQUIRED_ENV = {
    "LLM_PROVIDER": "anthropic",
    "LLM_API_KEY": "sk-ant-test",
    "LLM_MODEL": "claude-sonnet-5",
    "WHISPER_PROVIDER": "openai",
    "WHISPER_API_KEY": "sk-test",
}

def _set_required(monkeypatch, **overrides):
    values = {**REQUIRED_ENV, **overrides}
    for k, v in values.items():
        monkeypatch.setenv(k, v)

def test_load_config_reads_required_fields(monkeypatch):
    _set_required(monkeypatch)
    config = load_config()
    assert isinstance(config, Config)
    assert config.llm_provider == "anthropic"
    assert config.llm_api_key == "sk-ant-test"
    assert config.whisper_provider == "openai"

def test_load_config_missing_key_raises(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    _set_required(monkeypatch)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    with pytest.raises(ConfigError):
        load_config()

def test_load_config_defaults(monkeypatch):
    _set_required(monkeypatch)
    config = load_config()
    assert config.cookies_path == "cookies.txt"
    assert config.dirty_threshold == 10
    assert config.settle_threshold == 3
    assert config.settle_frames == 3
    assert config.sample_interval_s == 2.0
    assert config.dirty_timeout_s == 25.0
    assert config.pip_mask_roi is None

def test_pip_mask_roi_parsing(monkeypatch):
    _set_required(monkeypatch, PIP_MASK_ROI="10,20,100,80")
    config = load_config()
    assert config.pip_mask_roi == (10, 20, 100, 80)
