import base64
from typing import Protocol

import anthropic

from lecturepipe.config import Config, ConfigError


class LLMClient(Protocol):
    def complete(self, messages: list[dict]) -> str:
        ...


def _to_anthropic_content(content):
    if isinstance(content, str):
        return content
    blocks = []
    for block in content:
        if block["type"] == "text":
            blocks.append({"type": "text", "text": block["text"]})
        elif block["type"] == "image":
            with open(block["path"], "rb") as f:
                data = base64.b64encode(f.read()).decode()
            blocks.append({
                "type": "image",
                "source": {"type": "base64", "media_type": "image/png", "data": data},
            })
        else:
            raise ValueError(f"unknown content block type: {block['type']}")
    return blocks


class AnthropicClient:
    def __init__(self, api_key: str, model: str, client=None):
        self._client = client or anthropic.Anthropic(api_key=api_key)
        self._model = model

    def complete(self, messages: list[dict]) -> str:
        converted = [
            {"role": m["role"], "content": _to_anthropic_content(m["content"])}
            for m in messages
        ]
        response = self._client.messages.create(
            model=self._model, max_tokens=4096, messages=converted,
        )
        return response.content[0].text


def get_llm_client(config: Config) -> LLMClient:
    if config.llm_provider == "anthropic":
        return AnthropicClient(config.llm_api_key, config.llm_model)
    raise ConfigError(f"llm provider '{config.llm_provider}' is not implemented")
