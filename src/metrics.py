"""Deterministic analytics layer. All maths lives here, never in the LLM.

Every function returns a MetricResult so the API can expose both a primary
scalar value and the supporting details / source rows.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from src.config import AS_OF
from src.data import Dataset
from src.errors import Unanswerable


@dataclass
class MetricResult:
    value: Any
    unit: str | None
    details: dict[str, Any] = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)


def _sources(df: pd.DataFrame, filename: str, id_col: str, limit: int = 50) -> list[str]:
    if df.empty:
        return []
    ids = [str(x) for x in df[id_col].head(limit).tolist()]
    out = [f"{filename}:{x}" for x in ids]
    if len(df) > limit:
        out.append(f"{filename}:(+{len(df) - limit} more rows)")
    return out


def _timestamp(value: str | None, default: str = AS_OF) -> pd.Timestamp:
    try:
        return pd.Timestamp(value or default)
    except Exception as exc:  # invalid date supplied by the router
        raise Unanswerable(f"Invalid date '{value}'.") from exc


def _spend_rows(ds: Dataset, project: str | None, as_of: pd.Timestamp) -> pd.DataFrame:
    rows = ds.timesheets[ds.timesheets["work_date"] <= as_of]
    if project:
        rows = rows[rows["project"] == project]
    return rows


def hours_in_window(
    ds: Dataset,
    project: str | None = None,
    start: str | None = None,
    end: str | None = None,
) -> MetricResult:
    start_ts = _timestamp(start, "2026-10-01")
    end_ts = _timestamp(end, "2026-10-31")
    if end_ts < start_ts:
        raise Unanswerable("The end date cannot be before the start date.")

    canonical = ds.resolve_project(project)
    rows = ds.timesheets[
        (ds.timesheets["work_date"] >= start_ts)
        & (ds.timesheets["work_date"] <= end_ts)
    ]
    if canonical:
        rows = rows[rows["project"] == canonical]

    by_project = {
        str(k): round(float(v), 2)
        for k, v in rows.groupby("project")["hours"].sum().items()
    }
    return MetricResult(
        value=round(float(rows["hours"].sum()), 2),
        unit="hours",
        details={
            "project": canonical or "ALL",
            "start": str(start_ts.date()),
            "end": str(end_ts.date()),
            "rows": int(len(rows)),
            "by_project": by_project,
        },
        sources=_sources(rows, "timesheets.csv", "entry_id"),
    )


def spend_vs_budget(
    ds: Dataset,
    project: str | None,
    as_of: str | None = None,
) -> MetricResult:
    canonical = ds.resolve_project(project)
    if not canonical:
        raise Unanswerable("Please specify a project for the budget question.")

    as_of_ts = _timestamp(as_of)
    rows = _spend_rows(ds, canonical, as_of_ts)
    spend = float(rows["cost_inr"].sum())

    budget_rows = ds.budgets[
        (ds.budgets["project"] == canonical)
        & (ds.budgets["effective_from"] <= as_of_ts)
    ].sort_values(["effective_from", "version"])
    if budget_rows.empty:
        raise Unanswerable(
            f"No approved budget is in force for {canonical} as of {as_of_ts.date()}."
        )

    budget_row = budget_rows.iloc[-1]
    budget = float(budget_row["approved_budget_inr"])
    variance = spend - budget  # positive == over budget
    pct = (spend / budget * 100.0) if budget else None

    return MetricResult(
        value=round(variance, 2),
        unit="INR",
        details={
            "project": canonical,
            "as_of": str(as_of_ts.date()),
            "spend_inr": round(spend, 2),
            "budget_inr": round(budget, 2),
            "variance_inr": round(variance, 2),
            "utilisation_pct": round(pct, 2) if pct is not None else None,
            "budget_id": str(budget_row["budget_id"]),
            "budget_version": int(budget_row["version"]),
            "budget_effective_from": str(budget_row["effective_from"].date()),
        },
        sources=(
            _sources(rows, "timesheets.csv", "entry_id")
            + [f"budgets.csv:{budget_row['budget_id']}"]
        ),
    )


def milestone_slip(ds: Dataset, milestone_id: str | None) -> MetricResult:
    mid = ds.resolve_milestone(milestone_id)
    rows = ds.milestones[ds.milestones["milestone_id"] == mid]
    if rows.empty:
        raise Unanswerable(f"Unknown milestone '{milestone_id}'.")

    v1_rows = rows[rows["version"] == 1]
    if v1_rows.empty:
        raise Unanswerable(f"Milestone {mid} has no baseline version 1.")
    v1 = v1_rows.iloc[0]
    latest = rows.sort_values("version").iloc[-1]

    if pd.isna(v1["planned_date"]) or pd.isna(latest["current_date"]):
        raise Unanswerable(f"Milestone {mid} has incomplete dates.")

    slip = int((latest["current_date"] - v1["planned_date"]).days)

    sources = [f"milestones.csv:{mid}:v1"]
    if int(latest["version"]) != 1:
        sources.append(f"milestones.csv:{mid}:v{int(latest['version'])}")

    return MetricResult(
        value=slip,
        unit="days",
        details={
            "milestone_id": mid,
            "milestone_name": str(v1["milestone_name"]),
            "project": str(v1["project"]),
            "slip_days": slip,
            "planned_date": str(v1["planned_date"].date()),
            "current_date": str(latest["current_date"].date()),
            "latest_version": int(latest["version"]),
            "status": str(latest["status"]),
        },
        sources=sources,
    )


def open_tickets(
    ds: Dataset,
    project: str | None = None,
    as_of: str | None = None,
) -> MetricResult:
    as_of_ts = _timestamp(as_of)
    canonical = ds.resolve_project(project)

    # Include every event on or before the as-of date (end-of-day inclusive).
    rows = ds.tickets[ds.tickets["event_at"] < as_of_ts + pd.Timedelta(days=1)]
    if canonical:
        rows = rows[rows["project"] == canonical]

    latest = (
        rows.sort_values(["ticket_id", "event_at"])
        .drop_duplicates(subset=["ticket_id"], keep="last")
    )
    open_rows = latest[latest["status"] != "closed"]

    by_project = {
        str(k): int(v) for k, v in open_rows.groupby("project")["ticket_id"].nunique().items()
    }
    ticket_list = [
        {
            "ticket_id": str(r["ticket_id"]),
            "project": str(r["project"]),
            "status": str(r["status"]),
            "last_event_at": r["event_at"].isoformat(sep=" "),
        }
        for _, r in open_rows.sort_values(["project", "ticket_id"]).iterrows()
    ]

    return MetricResult(
        value=int(len(open_rows)),
        unit="tickets",
        details={
            "scope": canonical or "ALL",
            "as_of": str(as_of_ts.date()),
            "count": int(len(open_rows)),
            "by_project": by_project,
            "tickets": ticket_list,
        },
        sources=_sources(open_rows, "tickets.csv", "event_id"),
    )


def spend_for_code(
    ds: Dataset,
    code: str | None = None,
    as_of: str | None = None,
) -> MetricResult:
    """Total spend for a code, rolling legacy codes into the current project."""
    as_of_ts = _timestamp(as_of)
    raw = str(code).strip().upper() if code else None
    canonical = ds.resolve_project(raw) if raw else None

    rows = _spend_rows(ds, canonical, as_of_ts)
    spend = float(rows["cost_inr"].sum())

    if raw:
        literal_rows = ds.timesheets[
            (ds.timesheets["work_date"] <= as_of_ts)
            & (ds.timesheets["project_code"] == raw)
        ]
        literal_spend = float(literal_rows["cost_inr"].sum())
        alias_applied = canonical is not None and raw != canonical
    else:
        literal_spend = spend
        alias_applied = False

    return MetricResult(
        value=round(spend, 2),
        unit="INR",
        details={
            "code": raw or "ALL",
            "canonical_project": canonical or "ALL",
            "as_of": str(as_of_ts.date()),
            "spend_inr": round(spend, 2),
            "literal_code_spend_inr": round(literal_spend, 2),
            "alias_applied": alias_applied,
            "rows": int(len(rows)),
        },
        sources=_sources(rows, "timesheets.csv", "entry_id"),
    )
