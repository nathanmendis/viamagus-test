"""Agent orchestration: route -> validate -> compute -> templated answer."""
from __future__ import annotations

import uuid
from typing import Any

from src import metrics, router
from src.config import AS_OF, OFFICIAL_QUESTIONS
from src.data import Dataset
from src.errors import Unanswerable
from src.metrics import MetricResult


def compute_intent(ds: Dataset, intent: str, args: dict[str, Any]) -> MetricResult:
    """Dispatch an intent to the deterministic analytics layer."""
    if intent == "hours_in_window":
        return metrics.hours_in_window(
            ds,
            project=args.get("project"),
            start=args.get("start"),
            end=args.get("end"),
        )
    if intent == "spend_vs_budget":
        return metrics.spend_vs_budget(
            ds, project=args.get("project"), as_of=args.get("as_of")
        )
    if intent == "milestone_slip":
        return metrics.milestone_slip(ds, milestone_id=args.get("milestone_id"))
    if intent == "open_tickets":
        return metrics.open_tickets(
            ds, project=args.get("project"), as_of=args.get("as_of")
        )
    if intent == "spend_for_code":
        return metrics.spend_for_code(
            ds, code=args.get("code"), as_of=args.get("as_of")
        )
    raise Unanswerable(f"Unsupported intent '{intent}'.")


def _inr(value: float) -> str:
    return f"INR {value:,.0f}"


def render_answer(intent: str, result: MetricResult) -> str:
    details = result.details

    if intent == "hours_in_window":
        scope = "all projects" if details["project"] == "ALL" else details["project"]
        return (
            f"{result.value:g} hours were booked on {scope} between "
            f"{details['start']} and {details['end']}."
        )

    if intent == "spend_vs_budget":
        direction = "over" if details["variance_inr"] >= 0 else "under"
        pct = details.get("utilisation_pct")
        pct_text = f" ({pct:.1f}% used)" if pct is not None else ""
        return (
            f"{details['project']} spent {_inr(details['spend_inr'])} against an approved "
            f"budget of {_inr(details['budget_inr'])} as of {details['as_of']} - "
            f"{direction} budget by {_inr(abs(details['variance_inr']))}{pct_text}."
        )

    if intent == "milestone_slip":
        version_note = (
            f" (v{details['latest_version']})" if details["latest_version"] != 1 else ""
        )
        return (
            f"{details['milestone_name']} ({details['milestone_id']}, {details['project']}) "
            f"has slipped {details['slip_days']} days: planned {details['planned_date']} "
            f"(v1), current {details['current_date']}{version_note}."
        )

    if intent == "open_tickets":
        scope = "all projects" if details["scope"] == "ALL" else details["scope"]
        return (
            f"{details['count']} ticket(s) are open as of {details['as_of']} for {scope}."
        )

    if intent == "spend_for_code":
        if details["canonical_project"] == "ALL":
            return (
                f"Total spend across all projects as of {details['as_of']} is "
                f"{_inr(details['spend_inr'])}."
            )
        alias_note = (
            f" (including rows booked under the legacy code {details['code']})"
            if details["alias_applied"]
            else ""
        )
        return (
            f"Total spend for {details['code']} as of {details['as_of']} is "
            f"{_inr(details['spend_inr'])}; rows booked under the canonical project "
            f"{details['canonical_project']} are included{alias_note}."
        )

    raise Unanswerable(f"No answer template for intent '{intent}'.")


def ask(
    question: str,
    ds: Dataset,
    *,
    trace_id: str | None = None,
    question_id: str | None = None,
    use_llm: bool = True,
) -> dict[str, Any]:
    trace_id = trace_id or str(uuid.uuid4())
    question = str(question or "").strip()
    if not question:
        return {
            "answer": None,
            "status": "unanswerable",
            "trace_id": trace_id,
            "sources": [],
            "note": "The question is empty.",
        }

    route = router.route(
        question,
        ds,
        trace_id=trace_id,
        question_id=question_id,
        use_llm=use_llm,
    )

    try:
        if route["intent"] == "unsupported":
            raise Unanswerable(
                route.get("reason")
                or "This question cannot be answered from the provided datasets."
            )
        result = compute_intent(ds, route["intent"], route["args"])
        return {
            "answer": render_answer(route["intent"], result),
            "status": "ok",
            "trace_id": trace_id,
            "sources": result.sources,
            "note": None,
            "metric": route["intent"],
            "value": result.value,
            "unit": result.unit,
            "details": result.details,
            "route_source": route.get("source"),
        }
    except Unanswerable as exc:
        return {
            "answer": None,
            "status": "unanswerable",
            "trace_id": trace_id,
            "sources": [],
            "note": str(exc),
            "metric": route.get("intent"),
            "route_source": route.get("source"),
        }
    except Exception as exc:  # never leak a stack trace through the API
        return {
            "answer": None,
            "status": "error",
            "trace_id": trace_id,
            "sources": [],
            "note": f"{type(exc).__name__}: {exc}",
            "metric": route.get("intent"),
            "route_source": route.get("source"),
        }


def build_metrics(ds: Dataset) -> dict[str, Any]:
    """Compute the six official metrics from the same functions as /api/ask."""
    values: dict[str, Any] = {}
    details: dict[str, Any] = {}
    sources: dict[str, list[str]] = {}

    for question_id, spec in OFFICIAL_QUESTIONS.items():
        try:
            if spec["intent"] == "unsupported":
                raise Unanswerable(
                    "No stakeholder/satisfaction data exists in the provided datasets."
                )
            result = compute_intent(ds, spec["intent"], spec["args"])
            values[question_id] = result.value
            details[question_id] = result.details
            sources[question_id] = result.sources
        except Unanswerable as exc:
            values[question_id] = None
            details[question_id] = {"reason": str(exc)}
            sources[question_id] = []
        except Exception as exc:
            values[question_id] = None
            details[question_id] = {"error": f"{type(exc).__name__}: {exc}"}
            sources[question_id] = []

    return {
        "status": "ok",
        "as_of": AS_OF,
        "metrics": values,
        "details": details,
        "sources": sources,
    }
