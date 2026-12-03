"""Routing layer: the LLM only maps a question to an intent + arguments.

It never calculates anything. If the LLM is unavailable or returns something
that cannot be used, a deterministic keyword router takes over so the API
still works.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

from src import llm
from src.config import AS_OF
from src.data import Dataset

VALID_INTENTS = {
    "hours_in_window",
    "spend_vs_budget",
    "milestone_slip",
    "open_tickets",
    "spend_for_code",
    "unsupported",
}

_MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}


def _unsupported(reason: str, source: str = "fallback") -> dict[str, Any]:
    return {"intent": "unsupported", "args": {}, "reason": reason, "source": source}


def _month_window(text: str) -> tuple[str, str] | None:
    lowered = text.lower()
    for name, index in _MONTHS.items():
        if re.search(rf"\b{name}", lowered):
            # Prefer a year written next to the month (e.g. "October 2026"),
            # not the year inside a project code such as NMB-2025.
            adjacent = re.search(
                rf"\b{name}\w*\s*,?\s*(20\d{{2}})\b", lowered
            ) or re.search(rf"\b(20\d{{2}})\s+{name}", lowered)
            year = int(adjacent.group(1)) if adjacent else 2026
            start = date(year, index, 1)
            end = (
                date(year, 12, 31)
                if index == 12
                else date(year, index + 1, 1) - timedelta(days=1)
            )
            return str(start), str(end)
    return None


def _find_date(text: str) -> str | None:
    match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    return match.group(1) if match else None


def _find_code(text: str, ds: Dataset) -> str | None:
    """Find a project/legacy code mentioned in the question."""
    upper = text.upper()
    codes = sorted(set(ds.projects) | set(ds.code_map), key=len, reverse=True)
    for code in codes:
        if code and code in upper:
            return code
    return None


def _find_milestone(text: str, ds: Dataset) -> str | None:
    """Find a milestone by id or by the words of its name."""
    lowered = text.lower()
    for mid in ds.milestones["milestone_id"].unique():
        if str(mid).lower() in lowered:
            return str(mid)

    tokens = set(re.findall(r"[a-z0-9]+", lowered))
    scored: list[tuple[int, str]] = []
    names = ds.milestones.drop_duplicates(subset=["milestone_id"])
    for _, row in names.iterrows():
        words = re.findall(r"[a-z0-9]+", str(row["milestone_name"]).lower())
        score = sum(1 for word in words if word in tokens)
        if score:
            scored.append((score, str(row["milestone_id"])))

    if not scored:
        return None
    best_score = max(score for score, _ in scored)
    best = [mid for score, mid in scored if score == best_score]
    return best[0] if len(best) == 1 else None


def _system_prompt(ds: Dataset) -> str:
    milestones = ds.milestones.drop_duplicates(subset=["milestone_id"])
    milestone_lines = [
        f"{r['milestone_id']} {r['milestone_name']} ({r['project']}, status {r['status']})"
        for _, r in milestones.iterrows()
    ]
    legacy = ", ".join(f"{k} -> {v}" for k, v in ds.code_map.items()) or "none"
    return f"""You are the routing component of an internal project reporting assistant.
Convert the user's question into ONE JSON object. Do not answer the question and do not calculate anything.
Return only JSON: {{"intent": "...", "args": {{...}}, "reason": "..."}}

Intents and arguments:
- hours_in_window: {{"project": "<code or null>", "start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}}
- spend_vs_budget: {{"project": "<code>", "as_of": "YYYY-MM-DD"}}
- milestone_slip: {{"milestone_id": "<MSxx or name>"}}
- open_tickets: {{"project": "<code or null>", "as_of": "YYYY-MM-DD"}}
- spend_for_code: {{"code": "<project or legacy code, or null for all>", "as_of": "YYYY-MM-DD"}}
- unsupported: {{}} with a reason

Known projects: {", ".join(ds.projects)}
Legacy project codes: {legacy}
Known milestones: {"; ".join(milestone_lines)}
Reporting date (default as_of): {AS_OF}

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
"""


def _parse_json(text: str | None) -> dict[str, Any] | None:
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except Exception:
        return None
    return parsed if isinstance(parsed, dict) else None


def _normalize(parsed: dict[str, Any] | None) -> dict[str, Any] | None:
    if not parsed:
        return None
    intent = str(parsed.get("intent", "")).strip().lower()
    if intent not in VALID_INTENTS:
        return None

    raw_args = parsed.get("args")
    args = dict(raw_args) if isinstance(raw_args, dict) else {}

    # Accept a couple of common key aliases from the model.
    if "project" not in args and "project_code" in args:
        args["project"] = args["project_code"]
    if "milestone_id" not in args:
        for key in ("milestone", "milestone_name"):
            if key in args:
                args["milestone_id"] = args[key]
                break
    if "code" not in args and "project_code" in args:
        args["code"] = args["project_code"]

    if intent == "hours_in_window":
        window = _month_window(json.dumps(args))
        args.setdefault("start", window[0] if window else "2026-10-01")
        args.setdefault("end", window[1] if window else "2026-10-31")
    elif intent in {"spend_vs_budget", "open_tickets", "spend_for_code"}:
        args.setdefault("as_of", AS_OF)

    if intent == "spend_vs_budget" and not args.get("project"):
        return None  # force the deterministic fallback
    if intent == "milestone_slip" and not args.get("milestone_id"):
        return None

    return {
        "intent": intent,
        "args": args,
        "reason": str(parsed.get("reason") or ""),
        "source": "llm",
    }


def fallback_route(question: str, ds: Dataset) -> dict[str, Any]:
    """Deterministic keyword router used when the LLM is unavailable."""
    lowered = question.lower()
    code = _find_code(question, ds)
    as_of = _find_date(question) or AS_OF

    if any(word in lowered for word in ("stakeholder", "satisfaction", "nps", "happiness")):
        return _unsupported(
            "There is no stakeholder/satisfaction data in the provided datasets."
        )

    if "ticket" in lowered:
        return {
            "intent": "open_tickets",
            "args": {"project": code, "as_of": as_of},
            "reason": "keyword: ticket",
            "source": "fallback",
        }

    if "budget" in lowered:
        if not code:
            return _unsupported(
                "Please name a project (for example HRB-2025) for the budget question."
            )
        return {
            "intent": "spend_vs_budget",
            "args": {"project": code, "as_of": as_of},
            "reason": "keyword: budget",
            "source": "fallback",
        }

    if any(word in lowered for word in ("hour", "timesheet", "booked")):
        start, end = _month_window(question) or ("2026-10-01", "2026-10-31")
        return {
            "intent": "hours_in_window",
            "args": {"project": code, "start": start, "end": end},
            "reason": "keyword: hours",
            "source": "fallback",
        }

    if any(word in lowered for word in ("slip", "late", "delay", "milestone")):
        milestone_id = _find_milestone(question, ds)
        if milestone_id is None:
            slipped = ds.milestones[ds.milestones["status"] == "slipped"][
                "milestone_id"
            ].unique()
            if len(slipped) == 1:
                milestone_id = str(slipped[0])
        if milestone_id is None:
            return _unsupported(
                "Please name a milestone (for example 'Pilot complete') for the slip question."
            )
        return {
            "intent": "milestone_slip",
            "args": {"milestone_id": milestone_id},
            "reason": "keyword: milestone",
            "source": "fallback",
        }

    if any(word in lowered for word in ("spend", "cost", "spent")):
        return {
            "intent": "spend_for_code",
            "args": {"code": code, "as_of": as_of},
            "reason": "keyword: spend",
            "source": "fallback",
        }

    return _unsupported(
        "This question is outside the supported metrics (hours, budget, milestones, "
        "tickets, spend)."
    )


def route(
    question: str,
    ds: Dataset,
    *,
    trace_id: str,
    question_id: str | None = None,
    use_llm: bool = True,
) -> dict[str, Any]:
    if use_llm:
        try:
            response = llm.complete(
                [
                    {"role": "system", "content": _system_prompt(ds)},
                    {"role": "user", "content": question},
                ],
                trace_id=trace_id,
                question_id=question_id,
                temperature=0.0,
                max_tokens=300,
            )
            normalized = _normalize(_parse_json(response.get("content")))
            if normalized:
                if normalized["intent"] == "unsupported":
                    # The model can be overly cautious. If the deterministic
                    # router recognises a supported intent, prefer it.
                    fallback = fallback_route(question, ds)
                    if fallback["intent"] != "unsupported":
                        fallback["source"] = "fallback_override"
                        return fallback
                return normalized
        except Exception:
            # Fall through to the deterministic router; the failed call is
            # still recorded in llm_calls.jsonl by llm.complete().
            pass

    return fallback_route(question, ds)
