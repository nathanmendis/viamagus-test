"""LLM client adapted from Starter/llm_client.py.

Adds the two things the starter is missing for the Cadra proxy:
  * an Authorization: Bearer <token> header
  * a default model / base URL
The JSONL log row keeps the starter's fields, so Starter/sum_traces.py works
unchanged against llm_calls.jsonl.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

from src import config


def _chat_url() -> str:
    base = config.LLM_BASE_URL.rstrip("/")
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def _extract_content(parsed: Any) -> str | None:
    try:
        return parsed["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None


def _write_log(row: dict[str, Any]) -> None:
    try:
        config.LLM_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with config.LLM_LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, default=str) + "\n")
    except Exception:
        # Logging must never take down an answer.
        pass


def complete(
    messages: list[dict[str, str]],
    *,
    trace_id: str | None = None,
    question_id: str | None = None,
    model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 400,
) -> dict[str, Any]:
    """Call the chat-completions endpoint and append one row to the JSONL log."""
    trace_id = trace_id or str(uuid.uuid4())
    payload = {
        "model": model or config.LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        # Some OpenAI-compatible gateways (e.g. behind Cloudflare) reject the
        # default "Python-urllib" user agent.
        "User-Agent": "ProjectDashboard/1.0",
    }
    token = config.get_api_key()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    started = time.perf_counter()
    status: int | None = None
    raw = ""
    error: str | None = None
    try:
        req = urllib.request.Request(_chat_url(), data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=config.LLM_TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace") if exc.fp else ""
        status = exc.code
        error = f"HTTPError:{status}"
    except Exception as exc:  # network/timeout/etc.
        error = f"{type(exc).__name__}: {exc}"

    latency_ms = (time.perf_counter() - started) * 1000
    try:
        parsed = json.loads(raw) if raw else None
    except Exception:
        parsed = None

    usage = (parsed or {}).get("usage") or {}
    tokens = usage.get("total_tokens") or (
        (usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0)
    )
    cost = usage["cost"] if "cost" in usage else usage.get("cost_usd")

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
    _write_log(row)

    return {
        "content": _extract_content(parsed),
        "row": row,
        "error": error,
        "http_status": status,
    }
