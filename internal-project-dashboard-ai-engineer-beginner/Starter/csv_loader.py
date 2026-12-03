"""Load the shipped project CSVs. No cleaning and no agent logic."""
from __future__ import annotations

import csv
from pathlib import Path


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_pack(data_dir: Path) -> dict[str, list[dict[str, str]]]:
    data_dir = Path(data_dir)
    return {
        "timesheets": load_csv(data_dir / "timesheets.csv"),
        "milestones": load_csv(data_dir / "milestones.csv"),
        "budgets": load_csv(data_dir / "budgets.csv"),
        "tickets": load_csv(data_dir / "tickets.csv"),
    }
