"""HTTP server for the internal project dashboard.

Adapted from Starter/server.py (stdlib only). Implements:
  GET  /health
  GET  /api/metrics
  POST /api/ask  {"question": "..."}
  GET  /            -> dashboard.html
  GET  /dashboard.html
"""
from __future__ import annotations

import json
import os
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import agent
from src.config import AS_OF, DASHBOARD_PATH
from src.data import Dataset, load_dataset

_DATASET: Dataset | None = None


def _dataset() -> Dataset:
    global _DATASET
    if _DATASET is None:
        _DATASET = load_dataset()
    return _DATASET


class Handler(BaseHTTPRequestHandler):
    server_version = "ProjectDashboard/1.0"

    # ------------------------------------------------------------------ helpers
    def _send(self, code: int, obj: Any) -> None:
        raw = json.dumps(obj, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, path: Path) -> None:
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return self._send(404, {"status": "error", "error": "dashboard not found"})
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    # -------------------------------------------------------------------- HTTP
    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path == "/health":
            return self._send(200, {"status": "ok"})
        if path == "/api/metrics":
            try:
                return self._send(200, agent.build_metrics(_dataset()))
            except Exception as exc:
                return self._send(
                    500,
                    {"status": "error", "error": f"{type(exc).__name__}: {exc}"},
                )
        if path in {"/", "/index.html", "/dashboard.html", "/static/dashboard.html"}:
            return self._send_html(DASHBOARD_PATH)
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        return self._send(404, {"status": "error", "error": "not found"})

    def do_POST(self) -> None:
        path = self.path.split("?")[0]
        if path != "/api/ask":
            return self._send(404, {"status": "error", "error": "not found"})

        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return self._send(400, {"status": "error", "error": "invalid JSON body"})
        if not isinstance(body, dict):
            return self._send(400, {"status": "error", "error": "JSON body must be an object"})

        question = body.get("question")
        trace_id = str(uuid.uuid4())

        # Liveness convention from the starter: JSON + trace_id, no model call.
        if question == "ping":
            return self._send(
                200,
                {
                    "answer": None,
                    "status": "ok",
                    "trace_id": trace_id,
                    "sources": [],
                    "note": None,
                },
            )

        if not isinstance(question, str) or not question.strip():
            return self._send(
                400,
                {
                    "answer": None,
                    "status": "error",
                    "trace_id": trace_id,
                    "sources": [],
                    "note": "Provide a non-empty 'question' string.",
                },
            )

        try:
            result = agent.ask(question, _dataset(), trace_id=trace_id)
        except Exception as exc:
            return self._send(
                500,
                {
                    "answer": None,
                    "status": "error",
                    "trace_id": trace_id,
                    "sources": [],
                    "note": f"{type(exc).__name__}: {exc}",
                },
            )
        return self._send(200, result)

    def log_message(self, fmt: str, *args: Any) -> None:
        import sys

        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main(host: str = "0.0.0.0", port: int | None = None) -> None:
    port = port or int(os.environ.get("PORT", "8080"))
    _dataset()  # fail fast if the CSVs cannot be loaded
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"dashboard listening on http://127.0.0.1:{port}  (as of {AS_OF})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping")
        server.shutdown()


if __name__ == "__main__":
    main()
