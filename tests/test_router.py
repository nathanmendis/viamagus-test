"""Tests for the deterministic router (the fallback when the LLM is absent)."""
from __future__ import annotations

import unittest

from src import router
from src.data import load_dataset


class RouterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_dataset()

    def route(self, question):
        return router.fallback_route(question, self.ds)

    def test_hours_question(self):
        out = self.route("How many hours were booked on NMB-2025 in October 2026?")
        self.assertEqual(out["intent"], "hours_in_window")
        self.assertEqual(out["args"]["project"], "NMB-2025")
        self.assertEqual(out["args"]["start"], "2026-10-01")
        self.assertEqual(out["args"]["end"], "2026-10-31")

    def test_budget_question(self):
        out = self.route(
            "What is the spend versus budget for HRB-2025 as of 2026-10-31?"
        )
        self.assertEqual(out["intent"], "spend_vs_budget")
        self.assertEqual(out["args"]["project"], "HRB-2025")
        self.assertEqual(out["args"]["as_of"], "2026-10-31")

    def test_milestone_question_by_name(self):
        out = self.route("How many days has the KEL-2026 Pilot complete milestone slipped?")
        self.assertEqual(out["intent"], "milestone_slip")
        self.assertEqual(out["args"]["milestone_id"], "MS06")

    def test_total_open_tickets_question(self):
        out = self.route("How many tickets are open as of 2026-10-31?")
        self.assertEqual(out["intent"], "open_tickets")
        self.assertIsNone(out["args"]["project"])

    def test_legacy_code_spend_question(self):
        out = self.route("What is the total spend on PRJ-18 as of 2026-10-31?")
        self.assertEqual(out["intent"], "spend_for_code")
        self.assertEqual(out["args"]["code"], "PRJ-18")

    def test_stakeholder_question_is_unsupported(self):
        out = self.route("What is the stakeholder satisfaction score?")
        self.assertEqual(out["intent"], "unsupported")

    def test_off_topic_question_is_unsupported(self):
        out = self.route("Who won the football match last night?")
        self.assertEqual(out["intent"], "unsupported")


if __name__ == "__main__":
    unittest.main()
