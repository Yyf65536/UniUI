"""Bounded, single-host allocation journal, not a replacement for the shared ledger.

Use only after reserving this allocation from the two-machine total. Every
physical attempt is durably counted before send, including failures/timeouts.
No credentials, prompts, image payloads, or raw provider error messages are saved.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import uuid


class JournalClient:
    def __init__(self, client, path: Path, max_calls: int):
        if not isinstance(max_calls, int) or isinstance(max_calls, bool) or max_calls < 1:
            raise ValueError("max_calls must be a positive pre-reserved allocation")
        self.client, self.path, self.max_calls = client, path, max_calls
        path.parent.mkdir(parents=True, exist_ok=True)
        allocation = path.with_suffix(".allocation.json")
        if allocation.exists():
            if json.loads(allocation.read_text())["max_calls"] != max_calls:
                raise ValueError("Allocation cannot be silently changed or reset")
        else:
            with allocation.open("x", encoding="utf-8") as f:
                json.dump({"max_calls": max_calls, "scope": "reserved local share of existing global budget"}, f)

    def append(self, event):
        event["time_utc"] = datetime.now(timezone.utc).isoformat()
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def complete(self, messages, json_format=False):
        lock = self.path.with_suffix(".lock")
        # A leftover lock after a crash requires reconciliation, not auto-deletion.
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
        try:
            events = [json.loads(line) for line in self.path.read_text().splitlines()] if self.path.exists() else []
            if sum(e["event"] == "started" for e in events) >= self.max_calls:
                raise RuntimeError("LOCAL_ALLOCATION_EXHAUSTED")
            request_id = str(uuid.uuid4())
            self.append({"event": "started", "id": request_id, "model": getattr(self.client, "model", None),
                         "settings": {k: vars(self.client).get(k) for k in
                                      ('reasoning_effort', 'thinking', 'max_output_tokens', 'stream',
                                       'request_timeout', 'stream_deadline')}})
            try:
                response = self.client.complete(messages, json_format=json_format)
            except Exception as exc:
                text = getattr(self.client, "last_response_text", None)
                if isinstance(text, str):
                    self.save_response(request_id, text)
                self.append({"event": "failed", "id": request_id, "error_type": type(exc).__name__,
                             "response_model": vars(self.client).get("last_response_model"),
                             "transport": vars(self.client).get("last_transport"),
                             "usage": getattr(self.client, "last_usage", None), "cost": None})
                raise
            self.save_response(request_id, response)
            self.append({"event": "completed", "id": request_id,
                         "response_model": getattr(self.client, "last_response_model", None),
                         "transport": vars(self.client).get("last_transport"),
                         "usage": getattr(self.client, "last_usage", None), "cost": None})
            return response
        finally:
            lock.unlink()

    def save_response(self, request_id, text):
        directory = self.path.parent / "responses"
        directory.mkdir(exist_ok=True)
        (directory / (request_id + ".txt")).write_text(text, encoding="utf-8")
