# Artefact

Internal project dashboard — deterministic metrics with LLM routing only.

Reporting date: **2026-10-31**. All figures are synthetic. Source data: `timesheets.csv`,
`budgets.csv`, `milestones.csv`, `tickets.csv`. Full approach: `APPROACH.md`.

## Official traces

Each trace is one `/api/ask` call to the routing model (Groq, OpenAI-compatible endpoint,
`openai/gpt-oss-20b`). The trace ID is also written to `llm_calls.jsonl`.

| question_id | official_trace_id | notes |
|---|---|---|
| q1 | `fd3e9d80-82d2-4f09-8bb4-7cb5202c4c12` | LLM route → `hours_in_window` (NMB-2025, October 2026) |
| q2 | `16f244eb-5367-4553-8002-41f4bd7c5d62` | LLM route → `spend_vs_budget` (HRB-2025, as of 2026-10-31) |
| q3 | `a18237d5-bd0f-4f27-83db-8e9c46bfb709` | LLM route → `milestone_slip` (MS06 Pilot complete) |
| q4 | `59692d9b-7eea-455f-8dd2-4ce0ef6b3426` | LLM route → `open_tickets` (all projects, as of 2026-10-31) |
| q5 | `3f7bddf2-5300-4667-a2e0-fb7e51a53705` | LLM route → `spend_for_code` (PRJ-18 → ATL-2024) |
| q6 | `d540a72b-937b-468f-8dd9-eaad2f6868df` | LLM route → `unsupported`; no stakeholder data exists |

Reproduce with:

```bash
python -m src.solution eval
python internal-project-dashboard-ai-engineer-beginner/Starter/sum_traces.py llm_calls.jsonl
```

## Measurements

Latency is the sum of logged call latency for the official `trace_id`. Each official question
makes exactly one routing call.

| question_id | trace_id | latency_ms | tokens | cost |
|---|---|---|---|---|
| q1 | `fd3e9d80-82d2-4f09-8bb4-7cb5202c4c12` | 810.687 | 862 | n/a |
| q2 | `16f244eb-5367-4553-8002-41f4bd7c5d62` | 800.212 | 872 | n/a |
| q3 | `a18237d5-bd0f-4f27-83db-8e9c46bfb709` | 586.472 | 952 | n/a |
| q4 | `59692d9b-7eea-455f-8dd2-4ce0ef6b3426` | 1084.325 | 886 | n/a |
| q5 | `3f7bddf2-5300-4667-a2e0-fb7e51a53705` | 907.963 | 973 | n/a |
| q6 | `d540a72b-937b-468f-8dd9-eaad2f6868df` | 659.381 | 794 | n/a |

The Groq endpoint does not return a per-call cost, so `cost` is logged as `null` and
`sum_traces.py` reports it under `missing_cost`. Tokens are `total_tokens` from the provider
response.

## Eval set

| case_id | question_or_case | result |
|---|---|---|
| 1 | Duplicate bookings: “How many hours were booked on NMB-2025 in October 2026?” | **160 hours** after collapsing 4 duplicate booking groups (168 without de-duplication). Test `test_october_hours_nmb_after_dedupe` passes. |
| 2 | Legacy code: “What is the total spend on PRJ-18 as of 2026-10-31?” | **INR 1,020,000** for ATL-2024, not the literal INR 220,000 booked under PRJ-18. Test `test_legacy_code_spend_rolls_up` passes. |
| 3 | Unsupported: “What is the stakeholder satisfaction score?” | **`unanswerable`**, `answer: null`; no invented number. Test `test_unsupported_is_not_hallucinated` passes. |

The full suite (`python -m unittest discover -s tests -v`) contains **24 passing tests** covering
de-duplication, 8-hour days, budget versions, milestone baselines, ticket event ordering, legacy
codes, as-of cut-offs, routing, unsupported questions and end-to-end answers.

## Check against GET /api/metrics

`/api/metrics` and `/api/ask` call the same functions in `src/metrics.py`.

| question_id | `/api/metrics` value | `/api/ask` value | match |
|---|---|---|---|
| q1 | 160.0 hours | 160.0 hours | yes |
| q2 | 250000.0 (variance: spend − budget) | 250000.0 over budget | yes |
| q3 | 5 days | 5 days | yes |
| q4 | 9 tickets | 9 tickets | yes |
| q5 | 1020000.0 INR | 1020000.0 INR | yes |
| q6 | `null` | `answer: null`, status `unanswerable` | yes (both no value) |

Supporting detail behind each value:

- q1: NMB-2025 October rows = 35 after de-duplication; 160 hours.
- q2: HRB-2025 spend = 1,650,000; budget in force (B002, v2, effective 2026-10-01) = 1,400,000;
  variance = +250,000 (117.86% used).
- q3: MS06 Pilot complete, v1 planned 2026-10-30, latest current 2026-11-04 → 5 days.
- q4: 9 open tickets (KEL-2026 5, ATL-2024 1, HRB-2025 1, NMB-2025 1, QIL-2026 1).
- q5: PRJ-18 rows = 220,000; ATL-2024 total including them = 1,020,000.
- q6: no stakeholder/satisfaction/NPS field exists in any CSV.

## Prompt templates

The only LLM prompt is the router. It is intentionally narrow: it chooses an intent and
arguments and is forbidden from calculating. The live prompt (abridged placeholders) is:

```text
You are the routing component of an internal project reporting assistant.
Convert the user's question into ONE JSON object. Do not answer the question and do not calculate anything.
Return only JSON: {"intent": "...", "args": {...}, "reason": "..."}

Intents and arguments:
- hours_in_window: {"project": "<code or null>", "start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}
- spend_vs_budget: {"project": "<code>", "as_of": "YYYY-MM-DD"}
- milestone_slip: {"milestone_id": "<MSxx or name>"}
- open_tickets: {"project": "<code or null>", "as_of": "YYYY-MM-DD"}
- spend_for_code: {"code": "<project or legacy code, or null for all>", "as_of": "YYYY-MM-DD"}
- unsupported: {} with a reason

Known projects: <generated from budgets.csv / timesheets.csv>
Legacy project codes: PRJ-18 -> ATL-2024
Known milestones: <MSxx name (project, status) for every milestone>
Reporting date (default as_of): 2026-10-31

Available facts:
- timesheets.csv: one booking per employee/date/project with hours and cost.
- budgets.csv: approved budget versions with effective_from dates.
- milestones.csv: every milestone has planned_date, current_date and status.
- tickets.csv: ticket status events over time.

Rules:
- The backend computes every figure. Do not refuse a question just because it asks for a calculation.
- Questions about a named milestone (including "slip", "late" or "delay") must use milestone_slip; the dates are in milestones.csv.
- The datasets cover timesheets, budgets, milestones and tickets only.
- There is no stakeholder/satisfaction/NPS data. Such questions must use intent "unsupported".
- Use a project code exactly as listed. Use null when the question is about all projects.
- If the question truly cannot be answered from these datasets, use "unsupported" with a short reason.
```

Answer wording is **not** generated by the LLM. It uses fixed templates in `src/agent.py` so the
computed number is copied directly into the response, e.g.:

```text
{value} hours were booked on {project} between {start} and {end}.
{project} spent {spend} against an approved budget of {budget} as of {as_of} - {over/under} budget by {variance} ({pct}% used).
{milestone} ({id}, {project}) has slipped {days} days: planned {planned_v1}, current {current}.
{count} ticket(s) are open as of {as_of} for {scope}.
Total spend for {code} as of {as_of} is {spend}; rows booked under the canonical project {canonical} are included.
```

If the LLM is unavailable, returns invalid JSON, or omits required arguments, a deterministic
keyword router produces the same intent schema. If the LLM returns `unsupported` but the keyword
router finds a supported intent, the deterministic route is used (`fallback_override`).

## Where the assistant was wrong

1. **Month/year parsing.** The first deterministic router read the year from the project code
   (`NMB-2025`) and answered for October **2025**. Caught by
   `test_hours_question`; fixed by preferring a year written next to the month
   (“October 2026”) and defaulting to the reporting year.
2. **Milestone baseline.** An early implementation used the latest `planned_date`, which gives a
   false 0-day slip for MS01 and MS09 because their v2 planned dates were moved. The data
   dictionary requires the **v1** planned date; the test now asserts 14 and 3 days.
3. **Overly cautious model.** During an earlier Groq run, the router returned `unsupported` for
   the valid KEL-2026 milestone question. Fixed in two ways: the prompt now states that
   `milestones.csv` contains the dates, and an `unsupported` LLM answer is overridden when the
   deterministic router recognises a supported intent.
4. **Provider specifics.** The default `Python-urllib` user agent was blocked by Cloudflare (403),
   and the initially configured `llama-3.1-8b-instant` model was no longer available (404).
   Fixed by sending a normal user agent and using `openai/gpt-oss-20b` from the provider’s model
   list. Both were verified by inspecting the logged response bodies, not by guessing.
5. **Duplicate source row.** The milestone result cited version 1 twice when it was also the
   latest version; fixed so each source is listed once.
