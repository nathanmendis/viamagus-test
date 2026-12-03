"""Pandas data layer: load, clean and index the four assessment CSVs.

Cleaning rules come from DATA_DICTIONARY.md:
  * timesheets: one booking per (employee_id, work_date, project_code);
    keep the earlier entry_id on duplicates.
  * unit "day" means 8 hours.
  * project codes can be legacy: budgets.csv maps legacy_code -> project_code.
  * dates are parsed to pandas Timestamps and filtered by the caller.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.config import DATA_DIR
from src.errors import Unanswerable


def _read(path: Path) -> pd.DataFrame:
    # Keep everything as text first so empty strings are not turned into NaN.
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


def _norm_code(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.upper()


@dataclass
class Dataset:
    timesheets: pd.DataFrame
    milestones: pd.DataFrame
    budgets: pd.DataFrame
    tickets: pd.DataFrame
    code_map: dict[str, str]
    projects: tuple[str, ...]

    def resolve_project(self, value: str | None) -> str | None:
        """Return the canonical current project code (handles legacy codes)."""
        if value is None:
            return None
        key = str(value).strip().upper()
        if not key:
            return None
        key = self.code_map.get(key, key)
        if key in self.projects:
            return key
        raise Unanswerable(f"Unknown project code '{value}'.")

    def resolve_milestone(self, value: str | None) -> str:
        """Resolve a milestone id or a (partial) milestone name."""
        if value is None or not str(value).strip():
            raise Unanswerable("Please specify a milestone id or name.")
        key = str(value).strip().lower()
        rows = self.milestones

        exact = rows[rows["milestone_id"].str.lower() == key]
        if not exact.empty:
            return str(exact["milestone_id"].iloc[0])

        by_name = rows[rows["milestone_name"].str.lower().str.contains(key, regex=False)]
        ids = list(dict.fromkeys(by_name["milestone_id"]))
        if len(ids) == 1:
            return str(ids[0])
        if len(ids) > 1:
            raise Unanswerable(
                f"Ambiguous milestone '{value}'. Matches: {', '.join(map(str, ids))}."
            )
        raise Unanswerable(f"Unknown milestone '{value}'.")


def load_dataset(data_dir: str | Path = DATA_DIR) -> Dataset:
    data_dir = Path(data_dir)

    # ---------------------------------------------------------------- timesheets
    ts = _read(data_dir / "timesheets.csv")
    ts["entry_id"] = ts["entry_id"].str.strip()
    ts["employee_id"] = ts["employee_id"].str.strip()
    ts["project_code"] = _norm_code(ts["project_code"])
    ts["work_date"] = pd.to_datetime(ts["work_date"], format="%Y-%m-%d", errors="coerce")
    ts["hours_value"] = pd.to_numeric(ts["hours_value"], errors="coerce")
    ts["cost_inr"] = pd.to_numeric(ts["cost_inr"], errors="coerce")
    ts["unit"] = ts["unit"].str.strip().str.lower()
    ts["hours"] = ts["hours_value"] * ts["unit"].map({"hour": 1.0, "day": 8.0})

    ts = ts.dropna(subset=["work_date", "hours_value", "cost_inr", "hours"])
    # Same employee + date + project is a duplicate booking. Keep earlier entry_id.
    ts = ts.sort_values(["entry_id", "work_date"]).drop_duplicates(
        subset=["employee_id", "work_date", "project_code"], keep="first"
    )
    ts = ts.reset_index(drop=True)

    # ------------------------------------------------------------------ budgets
    budgets = _read(data_dir / "budgets.csv")
    budgets["budget_id"] = budgets["budget_id"].str.strip()
    budgets["project_code"] = _norm_code(budgets["project_code"])
    budgets["legacy_code"] = _norm_code(budgets["legacy_code"])
    budgets["version"] = pd.to_numeric(budgets["version"], errors="coerce").astype("Int64")
    budgets["effective_from"] = pd.to_datetime(
        budgets["effective_from"], format="%Y-%m-%d", errors="coerce"
    )
    budgets["approved_budget_inr"] = pd.to_numeric(
        budgets["approved_budget_inr"], errors="coerce"
    )

    # Legacy -> current code map (PRJ-18 -> ATL-2024).
    legacy = budgets[budgets["legacy_code"] != ""]
    code_map = dict(zip(legacy["legacy_code"], legacy["project_code"]))

    def canon(code: str) -> str:
        return code_map.get(code, code)

    ts["project"] = ts["project_code"].map(canon)
    budgets["project"] = budgets["project_code"]

    # --------------------------------------------------------------- milestones
    ms = _read(data_dir / "milestones.csv")
    ms["milestone_id"] = _norm_code(ms["milestone_id"])
    ms["project_code"] = _norm_code(ms["project_code"])
    ms["version"] = pd.to_numeric(ms["version"], errors="coerce").astype("Int64")
    ms["planned_date"] = pd.to_datetime(ms["planned_date"], format="%Y-%m-%d", errors="coerce")
    ms["current_date"] = pd.to_datetime(ms["current_date"], format="%Y-%m-%d", errors="coerce")
    ms["status"] = ms["status"].str.strip().str.lower()
    ms["project"] = ms["project_code"].map(canon)

    # ------------------------------------------------------------------ tickets
    tk = _read(data_dir / "tickets.csv")
    tk["event_id"] = tk["event_id"].str.strip()
    tk["ticket_id"] = tk["ticket_id"].str.strip().str.upper()
    tk["project_code"] = _norm_code(tk["project_code"])
    tk["event_at"] = pd.to_datetime(tk["event_at"], errors="coerce")
    tk["status"] = tk["status"].str.strip().str.lower()
    tk["project"] = tk["project_code"].map(canon)

    projects = tuple(
        sorted(
            {
                str(p)
                for p in (
                    set(budgets["project_code"])
                    | set(ts["project"])
                    | set(ms["project"])
                    | set(tk["project"])
                )
                if p
            }
        )
    )

    return Dataset(
        timesheets=ts,
        milestones=ms,
        budgets=budgets,
        tickets=tk,
        code_map=code_map,
        projects=projects,
    )
