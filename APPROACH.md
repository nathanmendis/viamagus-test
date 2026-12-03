# Approach

## Problem Summary

The company needs an internal project reporting system that answers questions about project
performance from four separate datasets: timesheets, budgets, milestones and tickets.

The data is intentionally messy: the same booking can appear twice, projects can be referenced
by legacy codes, time is recorded in hours and days, budgets and milestones have multiple
versions, and ticket state is stored as a stream of status events. The system therefore has to
clean and reconcile the files before it can report anything.

The goal is to answer the six predefined assessment questions — project hours, budget/variance,
milestone slip, open tickets, spend by code and the stakeholder score — plus arbitrary natural
language questions over the same metrics.

The two hard requirements are:

- **Accuracy** — every figure must be reproducible and must follow `DATA_DICTIONARY.md`.
- **Traceability** — every answer must cite the source rows it used and a `trace_id` that links
  to the recorded LLM call (latency, tokens and cost).

## Scope

In scope:

- Six official metrics exposed on `GET /api/metrics`.
- A natural-language interface on `POST /api/ask` covering hours, spend vs budget, milestone
  slip, open tickets and spend by project/legacy code.
- `GET /health` for liveness.
- A browser dashboard that shows the metrics and lets the user ask questions.
- Explicit `unanswerable` responses for questions the data cannot support.

Out of scope: authentication, write operations, persistence, arbitrary BI/SQL queries and
multi-turn conversation memory.

## Technical Approach

### Architecture

The solution is a **hybrid deterministic analytics architecture**. The LLM is used only to
understand and route a question; it never calculates a number.

| Layer | Implementation | Responsibility |
|---|---|---|
| Data layer | `src/data.py` (pandas) | Load the four CSVs, parse dates, de-duplicate, resolve legacy codes, normalise units |
| Analytics layer | `src/metrics.py` (pandas) | Pure functions for each metric; all filtering, aggregation and arithmetic |
| AI layer | `src/router.py` + `src/llm.py` | One LLM call that returns a JSON intent and arguments; keyword fallback |
| Validation layer | `src/agent.py` + `src/errors.py` | Intent whitelist, entity resolution, date checks, result checks, `UNANSWERABLE` |
| API layer | `src/server.py` (stdlib `http.server`) | `/health`, `/api/metrics`, `/api/ask`, static dashboard |
| Presentation | `src/static/dashboard.html` | Metric cards + ask panel with trace ID and sources |
| Operations | `src/solution.py` | `serve`, `metrics`, `ask`, `eval` commands |

### Data pipeline and reconciliation rules

`src/data.py` loads each CSV as text first (so empty fields stay empty), then applies the rules
from `DATA_DICTIONARY.md`:

1. **Timesheet duplicates** — a booking is unique on `(employee_id, work_date, project_code)`.
   Duplicate groups are collapsed to the earlier `entry_id`. This takes the pack from 189 to
   **185** rows. The four duplicate groups are all NMB-2025 bookings in October.
2. **Units** — a `day` is **8 hours**; `hour` rows are used as-is. Spend always comes from
   `cost_inr`, never rebuilt from hours.
3. **Legacy project codes** — `budgets.csv` maps `legacy_code -> project_code`. `PRJ-18` is
   rolled into **ATL-2024** for every timesheet and ticket row.
4. **Budget versions** — the approved budget in force on a date is the version with the latest
   `effective_from` on or before that date. HRB-2025 therefore uses version 2 (INR 1,400,000)
   from 1 October; NMB-2025 version 2 is not in force on 31 October.
5. **Milestone slip** — slip is the latest `current_date` minus the **version 1** `planned_date`.
   Later baseline versions do not move the original planned date.
6. **Ticket state** — a ticket is open if its last event on or before the as-of date has a status
   other than `closed`. `reopened` counts as open. Events after the date are ignored.
7. **As-of filtering** — questions that are "as of" a date include rows on or before that date.
   The four November bookings are excluded from 31 October figures. Calendar-window questions
   use an inclusive start/end range.

Each metric returns its primary value, supporting details and a list of source rows such as
`timesheets.csv:TS0001` or `budgets.csv:B002`.

### Metric definitions and computed values (as of 2026-10-31)

| Key | Definition | Value |
|---|---|---|
| `q1_hours_project_oct` | Sum of hours for NMB-2025 with `work_date` in October 2026, after de-duplication | **160 hours** (168 without de-duplication) |
| `q2_spend_vs_budget` | HRB-2025 spend minus the budget version in force; positive means over budget | **+250,000 INR** (1,650,000 spend vs 1,400,000 budget, 117.9% used) |
| `q3_milestone_slip_days` | Latest `current_date` minus v1 `planned_date` for MS06 (the only milestone marked `slipped`) | **5 days** |
| `q4_open_tickets` | Tickets whose last event on or before 2026-10-31 is not `closed`, all projects | **9** (KEL-2026 has 5) |
| `q5_spend_for_code` | Spend for legacy code PRJ-18, rolled up into ATL-2024 | **1,020,000 INR** (the literal PRJ-18 rows total 220,000) |
| `q6_stakeholder_score` | No stakeholder, satisfaction or NPS column exists in any dataset | **null / UNANSWERABLE** |

### AI layer: routing only

`src/router.py` makes a single `chat/completions` call with a system prompt that lists:

- the six intents and their argument schemas,
- the known project codes and legacy mappings,
- every milestone id, name, project and status,
- the reporting date,
- the available data (including that milestones contain dates).

The model must return JSON only, for example:

```json
{"intent":"hours_in_window","args":{"project":"NMB-2025","start":"2026-10-01","end":"2026-10-31"},"reason":"..."}
```

It is explicitly told **not** to answer the question or calculate anything. The response is
parsed, validated and normalised. If the model is unavailable, returns invalid JSON, or omits
required arguments, a deterministic keyword router takes over. If the model returns `unsupported`
but the keyword router recognises a supported intent, the deterministic route wins
(`fallback_override`) so that an overly cautious model cannot block a valid question.

### Validation and unsupported questions

`src/agent.py` dispatches the validated intent to `src/metrics.py`. Validation covers:

- intent whitelist,
- project resolution (including legacy codes),
- milestone resolution by id or name,
- ISO date parsing and start/end ordering,
- unknown entities raise `Unanswerable` instead of returning 0.

Unsupported questions return:

```json
{"answer": null, "status": "unanswerable", "sources": [], "note": "..."}
```

The stakeholder score is deliberately unanswerable because no such data exists. This is treated
as a hallucination guard, not as a failure.

### API contract

| Route | Response |
|---|---|
| `GET /health` | `{"status":"ok"}` |
| `GET /api/metrics` | `{"status":"ok","as_of":"2026-10-31","metrics":{...},"details":{...},"sources":{...}}` |
| `POST /api/ask` | `{"answer","status","trace_id","sources","note","value","unit","details","route_source"}` |
| `GET /` or `/dashboard.html` | dashboard page |

`POST /api/ask` with `{"question":"ping"}` returns JSON plus a `trace_id` **without** calling the
model, matching the starter's liveness convention.

### Configuration and deployment

`src/config.py` loads a `.env` file from the project root with a small stdlib parser (no extra
dependency). Precedence is:

1. real process environment variables (deployment platform),
2. values from `.env`,
3. the token already present in `opencode.json` as a local fallback only.

Supported keys: `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_TIMEOUT`, `PORT`,
`LLM_LOG_PATH`, `AS_OF_DATE`. `.env` is gitignored and `.env.example` documents the keys. The
current deployment configuration uses an OpenAI-compatible Groq endpoint with the
`openai/gpt-oss-20b` model.

### Tracing and evaluation

Every `/api/ask` creates one `trace_id` and passes it to the LLM call. `src/llm.py` appends a row
to `llm_calls.jsonl` containing `trace_id`, `question_id`, latency, tokens, cost, HTTP status and
the response body. The row format matches `Starter/sum_traces.py`, so the shipped aggregation
script works unchanged. Because the Groq endpoint does not return a cost field, cost is recorded
as `null` and reported as `n/a`.

### Dashboard

`src/static/dashboard.html` is dependency-free. It renders the six metrics as cards (with
supporting details), shows API health, and provides an ask box that displays the answer, status,
trace ID, route source, source rows and computed details.

## Pattern and why

The chosen pattern is **tool-style routing over a deterministic metrics layer**.

Why not let the LLM compute answers directly, or generate pandas/SQL? The assessment grades exact
figures that depend on subtle reconciliation rules (de-duplication, legacy codes, budget versions,
milestone baselines, ticket event ordering). An LLM doing arithmetic would be non-deterministic,
hard to trace and prone to silent errors. Letting it generate queries would also add an injection
surface.

Keeping the LLM at the routing boundary gives three benefits:

- **Accuracy** — the same Python function produces the metric for `/api/metrics`, `/api/ask` and
  the eval harness.
- **Traceability** — each answer has a trace ID, source row IDs and the rule that was applied.
- **Safety** — unsupported questions return `UNANSWERABLE`; the model cannot invent a stakeholder
  score.

## AI Tool Usage

Cadra (OpenCode) was used as the development assistant:

- **Exploration prompts** — read `DATA_DICTIONARY.md` and the four CSVs; identify duplicates,
  legacy codes, unit handling, future-dated rows and versioning rules.
- **Independent verification** — a throwaway script computed the expected values before any
  application code existed: 185 cleaned rows, 160 October hours for NMB-2025, 1,020,000 for
  PRJ-18, 14/3/5-day milestone slips, 9 open tickets.
- **Implementation prompts** — scaffold the pandas data layer, pure metrics functions, JSON
  router with fallback, stdlib HTTP server, dashboard and tests.
- **Debugging prompts** — review the router prompt for hallucination risk; align metric keys with
  the starter's API names; fix Windows console encoding in answer templates.
- **Test-driven prompts** — “write tests for every deliberate data trap” produced the 24-test
  suite used in the eval plan.
- **Deployment prompts** — add `.env` loading without a new dependency, document precedence and
  keep `opencode.json` untouched.

What worked well: giving the assistant the data dictionary and an explicit set of expected
numbers, then requiring tests for each trap. What did not work: asking the model to reason about
milestone dates without schema context — it returned `unsupported` for a valid question, which
led to the clearer prompt and the deterministic `fallback_override`.

## Evaluation plan

1. **Unit / integration tests** — `python -m unittest discover -s tests -v` runs 24 tests:
   data cleaning, every metric, legacy codes, budget versions, milestone baselines, ticket event
   ordering, router intents, unsupported handling, and end-to-end answers.
2. **Official eval** — `python -m src.solution eval` asks the six official questions through the
   real router and prints the trace ID, status, `/api/metrics` value, `/api/ask` value and answer.
3. **Trace measurement** — `python internal-project-dashboard-ai-engineer-beginner/Starter/sum_traces.py llm_calls.jsonl`
   aggregates latency, tokens and cost per trace ID.
4. **Artefact comparison** — `ARTEFACT.md` records the official trace IDs, measurements, the
   three eval cases and the `/api/metrics` vs `/api/ask` comparison.
5. **Manual check** — open the dashboard, confirm the cards and ask one supported and one
   unsupported question.

## Assumptions

- The assessment brief is distributed separately from the repository, so the six official
  questions are interpreted from the metric keys in `Starter/server.py`.
- `q1` = NMB-2025 October hours; `q2` = HRB-2025 variance (spend − budget); `q3` = MS06 (the only
  milestone with status `slipped`); `q4` = all projects; `q5` = PRJ-18; `q6` = stakeholder score.
- The reporting date is **2026-10-31** unless a question names another date.
- If the official wording names different entities, only the `args` in `src/config.py` change;
  the logic, API, dashboard and tests stay the same.

## Trade-offs & Limitations

- **In-memory pandas** — simple and fast for ~200 rows, but not a scalable warehouse design.
- **No persistence** — the dataset is reloaded from CSV at process start; there is no database.
- **Single-process server** — the stdlib `ThreadingHTTPServer` is adequate for the assessment,
  not for production load. CORS is open and there is no authentication.
- **LLM routing latency** — roughly 0.6–1.1 s per question in the recorded traces. If the LLM is
  slow or unavailable, the keyword router still answers (with `route_source: fallback`).
- **No cost data from the provider** — the Groq endpoint does not return a cost field, so the
  artefact reports `n/a` and `sum_traces.py` records a missing cost.
- **One-shot questions** — there is no conversational memory or clarification dialogue.
- **Regex/keyword fallback** — good for the expected domain, but unusual phrasing may be routed
  to `unanswerable`; the LLM path is the primary router.
- **Fuzzy milestone names** — the deterministic resolver matches ids and distinctive name words;
  highly ambiguous names are rejected rather than guessed.
- **Secrets** — `.env` and `opencode.json` are gitignored; no credentials are written into the
  application source.
