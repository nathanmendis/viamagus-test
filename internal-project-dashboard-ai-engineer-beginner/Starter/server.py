#!/usr/bin/env python3
"""Stub HTTP server for the assessment contract. No agent logic.

GET /health -> {"status": "ok"}
GET /api/metrics -> placeholder metrics object
POST /api/ask {"question": "..."} -> schema-shaped placeholder, including for "ping"

Replace the placeholder bodies with your agent's results. Leave the process
running when you submit.
"""
from __future__ import annotations

import json
import os
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8080"))

PLACEHOLDER_METRICS = {
    "status": "ok",
    "as_of": "2026-10-31",
    "metrics": {
        "q1_hours_project_oct": None,
        "q2_spend_vs_budget": None,
        "q3_milestone_slip_days": None,
        "q4_open_tickets": None,
        "q5_spend_for_code": None,
        "q6_stakeholder_score": None,
    },
}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        if self.path.split("?")[0] == "/health":
            return self._send(200, {"status": "ok"})
        if self.path.split("?")[0] == "/api/metrics":
            return self._send(200, PLACEHOLDER_METRICS)
        return self._send(404, {"status": "error", "error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0] != "/api/ask":
            return self._send(404, {"status": "error", "error": "not found"})
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            body = {}
        question = (body or {}).get("question")
        # Liveness uses {"question": "ping"} — return JSON and a trace_id, no model call.
        return self._send(200, {
            "answer": None,
            "status": "ok",
            "trace_id": str(uuid.uuid4()),
            "sources": [],
            "note": "stub — replace with your agent" if question != "ping" else None,
        })

    def log_message(self, fmt, *args):
        sys_stderr = __import__("sys").stderr
        sys_stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"stub listening on http://127.0.0.1:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
