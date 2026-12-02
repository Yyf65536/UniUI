"""Versioned transport for the symmetric bounded HTML ablation budget ladder."""
import time
from uniui.llm import OpenAIChatClient, provider_messages
from .length_policy_v1 import validate_output_tokens, stream_deadline_seconds


class BudgetChatClient(OpenAIChatClient):
    def complete(self, messages, json_format=False):
        self.last_usage = self.last_response_model = self.last_response_text = None
        started = time.monotonic()
        self.last_transport = {'stream': bool(getattr(self, 'stream', False)),
                               'finish_reason': None, 'reasoning_chars': 0, 'chunks': 0}
        limit = getattr(self, 'max_output_tokens', 8192)
        timeout = getattr(self, 'request_timeout', 180.0)
        validate_output_tokens(self.model, limit)
        self.last_transport['requested_max_tokens'] = limit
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
        required = stream_deadline_seconds(self.model, kwargs['max_tokens'])
        if deadline != required:
            raise ValueError('STREAM_DEADLINE_MUST_MATCH_BOUND_BUDGET')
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
