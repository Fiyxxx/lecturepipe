import base64
from types import SimpleNamespace

import pytest

from lecturepipe.config import Config, ConfigError
from lecturepipe.synthesis.llm_client import AnthropicClient, get_llm_client


def _cfg(**overrides):
    base = dict(
        llm_provider="anthropic", llm_api_key="x", llm_model="claude-sonnet-5",
        whisper_provider="openai", whisper_api_key="x",
        cookies_path="cookies.txt", panopto_base_url="",
        pip_mask_roi=None, dirty_threshold=10, settle_threshold=3,
        settle_frames=3, sample_interval_s=2.0, dirty_timeout_s=10.0,
    )
    base.update(overrides)
    return Config(**base)


class _FakeMessages:
    def __init__(self):
        self.last_kwargs = None

    def create(self, **kwargs):
        self.last_kwargs = kwargs
        return SimpleNamespace(content=[SimpleNamespace(text="section markdown")])


class _FakeAnthropicClient:
    def __init__(self):
        self.messages = _FakeMessages()


def test_complete_text_only(tmp_path):
    fake = _FakeAnthropicClient()
    client = AnthropicClient(api_key="x", model="claude-sonnet-5", client=fake)
    result = client.complete([{"role": "user", "content": "hello"}])
    assert result == "section markdown"
    assert fake.messages.last_kwargs["model"] == "claude-sonnet-5"


def test_complete_with_image_block_encodes_base64(tmp_path):
    img_path = tmp_path / "kf.png"
    img_path.write_bytes(b"\x89PNGfakebytes")
    fake = _FakeAnthropicClient()
    client = AnthropicClient(api_key="x", model="claude-sonnet-5", client=fake)

    client.complete([
        {"role": "user", "content": [
            {"type": "text", "text": "what's on this slide?"},
            {"type": "image", "path": str(img_path)},
        ]}
    ])

    sent_content = fake.messages.last_kwargs["messages"][0]["content"]
    image_block = next(b for b in sent_content if b["type"] == "image")
    assert image_block["source"]["data"] == base64.b64encode(img_path.read_bytes()).decode()
    assert image_block["source"]["media_type"] == "image/png"


def test_get_llm_client_anthropic_returns_client():
    client = get_llm_client(_cfg())
    assert isinstance(client, AnthropicClient)


def test_get_llm_client_unknown_provider_raises():
    with pytest.raises(ConfigError):
        get_llm_client(_cfg(llm_provider="openai"))
