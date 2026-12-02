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
    max_retries: int = 1
    retry_delay: float = 2.0


def with_retries(client: LLMClient, messages: list[dict[str, Any]], json_format: bool, retry: RetryConfig) -> str:
    if retry.max_retries < 1:
        raise ValueError("max_retries is the maximum physical attempts and must be >= 1")
    last_error: Exception | None = None
    for attempt in range(retry.max_retries):
        try:
            return client.complete(messages, json_format=json_format)
        except Exception as exc:  # pragma: no cover - backend dependent
            last_error = exc
            # Permission/auth/payment failures are not transient; never retry them.
            if getattr(exc, "status_code", None) in {400, 401, 402, 403, 404}:
                raise
            if attempt + 1 < retry.max_retries:
                time.sleep(retry.retry_delay)
    raise RuntimeError("LLM request failed after retries") from last_error


def provider_messages(messages: list[dict[str, Any]], provider: str) -> list[dict[str, Any]]:
    """Translate UniUI's provider-neutral image/text blocks into SDK wire shapes.

    The old export forwarded DashScope-style blocks to Responses/Anthropic,
    unlike the original experiment scripts, which had explicit adapters.
    """
    if provider == "dashscope":
        return messages
    converted = []
    for message in messages:
        blocks = message["content"]
        if isinstance(blocks, str):
            blocks = [{"text": blocks}]
        content = []
        for block in blocks:
            if "image" in block:
                uri = block["image"]
                if provider == "openai":
                    content.append({"type": "input_image", "image_url": uri})
                elif provider == "openai_chat":
                    content.append({"type": "image_url", "image_url": {"url": uri}})
                elif provider == "anthropic":
                    if not uri.startswith("data:") or ";base64," not in uri:
                        raise ValueError("Anthropic adapter requires a base64 data image")
                    header, data = uri.split(";base64,", 1)
                    content.append({"type": "image", "source": {"type": "base64", "media_type": header[5:], "data": data}})
                else:
                    raise ValueError(f"Unsupported message provider: {provider}")
            elif "text" in block:
                content.append({"type": "input_text" if provider == "openai" else "text", "text": block["text"]})
            else:
                raise ValueError("Unknown UniUI message block")
        converted.append({"role": message["role"], "content": content})
    return converted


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
            max_retries=0,
            timeout=180.0,
        )
        self.last_usage = None
        self.last_response_model = None
        self.last_response_text = None
        self.reasoning_effort = None

    def complete(self, messages: list[dict[str, Any]], json_format: bool = False) -> str:
        self.last_usage = None
        self.last_response_model = None
        self.last_response_text = None
        kwargs: dict[str, Any] = {"model": self.model, "input": provider_messages(messages, "openai"), "max_output_tokens": 8192}
        if getattr(self, "reasoning_effort", None):
            kwargs["reasoning"] = {"effort": self.reasoning_effort}
        if json_format:
            kwargs["text"] = {"format": {"type": "json_object"}}
        response = self.client.responses.create(**kwargs)
        self.last_usage = response.usage.model_dump() if response.usage else None
        self.last_response_model = response.model
        self.last_response_text = response.output_text
        if getattr(response, "status", None) != "completed":
            raise RuntimeError(f"Incomplete model response: {getattr(response, 'status', 'unknown')}")
        return response.output_text


class OpenAIChatClient(OpenAIClient):
    """Explicit Chat Completions transport for compatible visual providers.

    Does not switch endpoint/model or omit an image after a rejection. Preserve
    raw usage while normalizing its names for the shared physical-call ledger.
    """
    def complete(self, messages, json_format=False):
        self.last_usage = self.last_response_model = self.last_response_text = None
        started = time.monotonic()
        self.last_transport = {'stream': bool(getattr(self, 'stream', False)),
                               'finish_reason': None, 'reasoning_chars': 0, 'chunks': 0}
        limit = getattr(self, 'max_output_tokens', 8192)
        timeout = getattr(self, 'request_timeout', 180.0)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 131072:
            raise ValueError('max_output_tokens must be an integer in [1, 131072]')
        if not isinstance(timeout, (int, float)) or not 1 <= timeout <= 900:
            raise ValueError('request_timeout must be in [1, 900] seconds')
        kwargs = dict(model=self.model, messages=provider_messages(messages, 'openai_chat'),
                      max_tokens=limit, timeout=timeout)
        if getattr(self, 'reasoning_effort', None):
            kwargs['reasoning_effort'] = self.reasoning_effort
        thinking = getattr(self, 'thinking', None)
        if thinking is not None:
            if not self.model.startswith('deepseek') or thinking not in {'enabled', 'disabled'}:
                raise ValueError('Explicit thinking toggle is only verified for DeepSeek')
            kwargs['extra_body'] = {'thinking': {'type': thinking}}
        if json_format:
            kwargs['response_format'] = {'type':'json_object'}
        if self.last_transport['stream']:
            kwargs.update(stream=True, stream_options={'include_usage': True})
            return self._stream_complete(kwargs, started)
        response = self.client.chat.completions.create(**kwargs)
        self._record_usage(response)
        self.last_response_model = response.model
        choice = response.choices[0]
        self.last_response_text = choice.message.content or ''
        self.last_transport.update(finish_reason=choice.finish_reason, elapsed_seconds=time.monotonic()-started,
                                   reasoning_chars=len(getattr(choice.message, 'reasoning_content', None) or ''))
        self._require_complete()
        return self.last_response_text

    def _record_usage(self, response):
        raw = response.usage.model_dump() if response.usage else None
        if raw:
            self.last_usage = dict(raw, input_tokens=raw.get('prompt_tokens'),
                                   output_tokens=raw.get('completion_tokens'), raw_usage=raw)

    def _require_complete(self):
        if self.last_transport['finish_reason'] != 'stop' or not (self.last_response_text or '').strip():
            raise RuntimeError('Incomplete chat model response: '+str(self.last_transport['finish_reason']))

    def _stream_complete(self, kwargs, started):
        """Keep visible partial output and usage on errors; never persist reasoning text.

        request_timeout bounds a stalled network read. stream_deadline bounds the
        total when chunks arrive; a stalled read can overshoot by request_timeout.
        A missing final usage chunk remains unknown, never an inferred zero cost.
        """
        deadline = getattr(self, 'stream_deadline', 900)
        if not isinstance(deadline, (int, float)) or not 1 <= deadline <= 1800:
            raise ValueError('stream_deadline must be in [1, 1800] seconds')
        stream = None
        parts = []
        self.last_response_text = ''
        try:
            stream = self.client.chat.completions.create(**kwargs)
            for chunk in stream:
                elapsed = time.monotonic()-started
                if elapsed > deadline:
                    raise TimeoutError('CHAT_STREAM_DEADLINE')
                self.last_transport['chunks'] += 1
                self.last_transport.setdefault('first_chunk_seconds', elapsed)
                self.last_response_model = getattr(chunk, 'model', None) or self.last_response_model
                self._record_usage(chunk)
                for choice in chunk.choices:
                    if getattr(choice, 'index', 0) != 0:
                        continue
                    delta = choice.delta
                    content = getattr(delta, 'content', None)
                    if content:
                        if not isinstance(content, str):
                            raise TypeError('Expected text stream delta')
                        parts.append(content)
                        self.last_transport.setdefault('first_text_seconds', elapsed)
                    self.last_transport['reasoning_chars'] += len(getattr(delta, 'reasoning_content', None) or '')
                    if choice.finish_reason:
                        self.last_transport['finish_reason'] = choice.finish_reason
        finally:
            self.last_response_text = ''.join(parts)
            self.last_transport['elapsed_seconds'] = time.monotonic()-started
            if stream is not None:
                stream.close()
        self._require_complete()
        return self.last_response_text


class AnthropicClient:
    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None) -> None:
        import anthropic

        self.model = model
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"),
            base_url=base_url or os.environ.get("ANTHROPIC_BASE_URL"),
            max_retries=0,
            timeout=180.0,
        )

    def complete(self, messages: list[dict[str, Any]], json_format: bool = False) -> str:
        response = self.client.messages.create(model=self.model, max_tokens=8192, messages=provider_messages(messages, "anthropic"))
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
    if provider == "openai_chat":
        return OpenAIChatClient(model, api_key=api_key, base_url=base_url)
    if provider == "anthropic":
        return AnthropicClient(model, api_key=api_key, base_url=base_url)
    raise ValueError(f"Unsupported provider: {provider}")
