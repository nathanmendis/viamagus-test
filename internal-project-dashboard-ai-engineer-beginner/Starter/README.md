# Starter kit

This folder is plumbing only. It does not implement the agent, choose a pattern, or compute any official figure.

It contains:

- `csv_loader.py` — load the four shipped CSV files
- `llm_client.py` — wraps the LLM access in your setup; logs each call with `trace_id`, latency, tokens and cost
- `sum_traces.py` — add up latency, tokens and cost per `trace_id`
- `server.py` — a stub HTTP server for `GET /health`, `GET /api/metrics` and `POST /api/ask`
- `dashboard.html` — a minimal page that reads `GET /api/metrics` (you may replace it)

Start the stub with `python3 Starter/server.py` from your working copy (default port 8080). Leave it running when you submit, and check `GET /health` yourself. Point the routes at your agent when you are ready; do not expect the stub answers to be correct.
