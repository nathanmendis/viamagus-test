"""Central configuration for the internal project dashboard solution.

The six official metrics are declared here so `/api/metrics`, `/api/ask` and
the evaluation helper all use exactly the same definitions.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "internal-project-dashboard-ai-engineer-beginner"
DASHBOARD_PATH = ROOT / "src" / "static" / "dashboard.html"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (stdlib only).

    Real environment variables take precedence; values already present are
    never overwritten. This keeps deployment overrides (e.g. a platform's
    environment settings) working while still supporting a local .env file.
    """
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        os.environ.setdefault(key, value)


_load_dotenv(ROOT / ".env")


# Reporting date used by the assessment ("as of" defaults to this date).
AS_OF = os.environ.get("AS_OF_DATE", "2026-10-31")

# ---------------------------------------------------------------------------
# LLM (OpenAI-compatible endpoint). Configuration precedence:
#   1. real process environment variables (deployment platform)
#   2. values from .env in the project root (loaded at import time)
#   3. the token already configured in opencode.json (local fallback only)
# opencode.json is never modified.
# ---------------------------------------------------------------------------
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://proxy.cadra.info")
LLM_MODEL = os.environ.get("LLM_MODEL", "cadra/cadra")
LLM_TIMEOUT = float(os.environ.get("LLM_TIMEOUT", "60"))
LLM_LOG_PATH = Path(os.environ.get("LLM_LOG_PATH", str(ROOT / "llm_calls.jsonl")))

_PLACEHOLDER_TOKEN = "PASTE_CADRA_TOKEN_HERE"


def _token_from_opencode() -> str:
    """Local convenience: reuse the token already configured for OpenCode."""
    try:
        data = json.loads((ROOT / "opencode.json").read_text(encoding="utf-8"))
        token = (
            data.get("provider", {})
            .get("cadra", {})
            .get("options", {})
            .get("apiKey", "")
        )
        if token and token != _PLACEHOLDER_TOKEN:
            return token
    except Exception:
        pass
    return ""


def get_api_key() -> str:
    return (
        os.environ.get("CADRA_TOKEN")
        or os.environ.get("LLM_API_KEY")
        or _token_from_opencode()
    )


# ---------------------------------------------------------------------------
# Official questions.
#
# The assessment brief itself is distributed separately, so these are the
# canonical interpretations of the six metric keys exposed by the starter.
# Change only the args below if the official wording names a different
# project / milestone; no logic needs to change.
#
# Notes:
#  q2 value = spend - budget (positive means over budget).
#  q3 uses MS06, the only milestone explicitly marked "slipped".
#  q4 counts open tickets across all projects.
#  q5 asks for legacy code PRJ-18, which must roll up into ATL-2024.
#  q6 has no data source anywhere in the pack -> null / unanswerable.
# ---------------------------------------------------------------------------
OFFICIAL_QUESTIONS = {
    "q1_hours_project_oct": {
        "id": "q1",
        "intent": "hours_in_window",
        "args": {"project": "NMB-2025", "start": "2026-10-01", "end": "2026-10-31"},
        "label": "Hours booked on NMB-2025 in October 2026",
        "unit": "hours",
    },
    "q2_spend_vs_budget": {
        "id": "q2",
        "intent": "spend_vs_budget",
        "args": {"project": "HRB-2025", "as_of": AS_OF},
        "label": "HRB-2025 spend vs budget",
        "unit": "INR variance",
    },
    "q3_milestone_slip_days": {
        "id": "q3",
        "intent": "milestone_slip",
        "args": {"milestone_id": "MS06"},
        "label": "Milestone slip (KEL-2026 Pilot complete)",
        "unit": "days",
    },
    "q4_open_tickets": {
        "id": "q4",
        "intent": "open_tickets",
        "args": {"project": None, "as_of": AS_OF},
        "label": "Open tickets (all projects)",
        "unit": "tickets",
    },
    "q5_spend_for_code": {
        "id": "q5",
        "intent": "spend_for_code",
        "args": {"code": "PRJ-18", "as_of": AS_OF},
        "label": "Spend for legacy code PRJ-18",
        "unit": "INR",
    },
    "q6_stakeholder_score": {
        "id": "q6",
        "intent": "unsupported",
        "args": {},
        "label": "Stakeholder score",
        "unit": None,
    },
}

# Natural-language versions used by the eval helper and the artefact.
OFFICIAL_QUESTION_TEXT = {
    "q1_hours_project_oct": "How many hours were booked on NMB-2025 in October 2026?",
    "q2_spend_vs_budget": "What is the spend versus budget for HRB-2025 as of 2026-10-31?",
    "q3_milestone_slip_days": (
        "How many days has the KEL-2026 Pilot complete milestone slipped?"
    ),
    "q4_open_tickets": "How many tickets are open as of 2026-10-31?",
    "q5_spend_for_code": "What is the total spend on PRJ-18 as of 2026-10-31?",
    "q6_stakeholder_score": "What is the stakeholder satisfaction score?",
}
