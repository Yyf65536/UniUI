from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Protocol


class LLMClient(Protocol):
    def complete(self, messages: list[dict[str, Any]], json_format: bool = False) -> str:
        ...


@dataclass
class RetryConfig:
    max_retries: int = 5
    retry_delay: float = 2.0


def with_retries(client: LLMClient, messages: list[dict[str, Any]], json_format: bool, retry: RetryConfig) -> str:
    last_error: Exception | None = None
    for _ in range(retry.max_retries):
        try:
            return client.complete(messages, json_format=json_format)
        except Exception as exc:  # pragma: no cover - backend dependent
            last_error = exc
            time.sleep(retry.retry_delay)
    raise RuntimeError("LLM request failed after retries") from last_error


class DashScopeClient:
    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None) -> None:
        self.model = model
        self.api_key = api_key or os.environ.get("DASHSCOPE_API_KEY")
        self.base_url = base_url or os.environ.get("DASHSCOPE_BASE_URL")
        if not self.api_key:
            raise RuntimeError("DASHSCOPE_API_KEY is required for DashScope models")

    def complete(self, messages: list[dict[str, Any]], json_format: bool = False) -> str:
        import dashscope
        from dashscope import MultiModalConversation

        if self.base_url:
            dashscope.base_http_api_url = self.base_url

        kwargs: dict[str, Any] = {
            "api_key": self.api_key,
            "model": self.model,
            "messages": messages,
            "vl_high_resolution_images": True,
        }
        if json_format:
            kwargs["response_format"] = {"type": "json_object"}
        response = MultiModalConversation.call(**kwargs)
        content = response["output"]["choices"][0]["message"].content
        if isinstance(content, list):
            return "\n".join(item.get("text", "") for item in content if isinstance(item, dict))
        return str(content)


class OpenAIClient:
    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None) -> None:
        from openai import OpenAI

        self.model = model
        self.client = OpenAI(
            api_key=api_key or os.environ.get("OPENAI_API_KEY"),
            base_url=base_url or os.environ.get("OPENAI_BASE_URL"),
        )

    def complete(self, messages: list[dict[str, Any]], json_format: bool = False) -> str:
        kwargs: dict[str, Any] = {"model": self.model, "input": messages}
        if json_format:
            kwargs["text"] = {"format": {"type": "json_object"}}
        response = self.client.responses.create(**kwargs)
        return response.output_text


class AnthropicClient:
    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None) -> None:
        import anthropic

        self.model = model
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"),
            base_url=base_url or os.environ.get("ANTHROPIC_BASE_URL"),
        )

    def complete(self, messages: list[dict[str, Any]], json_format: bool = False) -> str:
        response = self.client.messages.create(model=self.model, max_tokens=8192, messages=messages)
        return response.content[0].text


def infer_provider(model: str) -> str:
    model_lower = model.lower()
    if "qwen" in model_lower:
        return "dashscope"
    if "claude" in model_lower:
        return "anthropic"
    return "openai"


def build_client(
    provider: str,
    model: str,
    base_url: str | None = None,
    api_key: str | None = None,
) -> LLMClient:
    provider = provider.lower()
    if provider == "auto":
        provider = infer_provider(model)
    if provider == "dashscope":
        return DashScopeClient(model, api_key=api_key, base_url=base_url)
    if provider == "openai":
        return OpenAIClient(model, api_key=api_key, base_url=base_url)
    if provider == "anthropic":
        return AnthropicClient(model, api_key=api_key, base_url=base_url)
    raise ValueError(f"Unsupported provider: {provider}")
