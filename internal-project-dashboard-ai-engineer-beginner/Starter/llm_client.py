"""Wraps the LLM access in your setup; logs each call with trace_id, latency, tokens, cost.

The logger retains the response body. It does not choose a pattern or compute figures.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

DEFAULT_LOG = Path("llm_calls.jsonl")


def log_path() -> Path:
    return Path(os.environ.get("LLM_LOG_PATH", DEFAULT_LOG))


def _base_url() -> str:
    return os.environ.get("LLM_BASE_URL", "").rstrip("/")


def complete(messages, *, trace_id: str | None = None,
             question_id: str | None = None, model: str | None = None) -> dict:
    """POST a chat-style request through the LLM access in your setup and append a log row.

    Returns the parsed JSON body when possible, plus http_status and latency_ms.
    """
    trace_id = trace_id or str(uuid.uuid4())
    payload = {"messages": messages}
    if model:
        payload["model"] = model
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    url = _base_url() + "/v1/chat/completions"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    started = time.perf_counter()
    status = None
    raw = ""
    error = None
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status = resp.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace") if e.fp else ""
        status = e.code
        error = f"HTTPError:{status}"
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
    latency_ms = (time.perf_counter() - started) * 1000
    try:
        parsed = json.loads(raw) if raw else None
    except Exception:
        parsed = None
    usage = (parsed or {}).get("usage") or {}
    tokens = usage.get("total_tokens") or (
        (usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0)
    )
    cost = usage.get("cost") or usage.get("cost_usd")
    row = {
        "request_id": str(uuid.uuid4()),
        "trace_id": trace_id,
        "question_id": question_id,
        "latency_ms": round(latency_ms, 3),
        "tokens": tokens,
        "cost": cost,
        "http_status": status,
        "error": error,
        "response_body": parsed if parsed is not None else raw,
    }
    path = log_path()
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=str) + "\n")
    return row
