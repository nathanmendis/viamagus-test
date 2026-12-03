"""End-to-end tests for the agent (LLM disabled, deterministic router)."""
from __future__ import annotations

import unittest

from src import agent
from src.config import OFFICIAL_QUESTIONS
from src.data import load_dataset


class AgentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_dataset()

    def ask(self, question):
        return agent.ask(question, self.ds, use_llm=False)

    def test_metrics_payload_has_six_values(self):
        payload = agent.build_metrics(self.ds)
        self.assertEqual(set(payload["metrics"]), set(OFFICIAL_QUESTIONS))
        self.assertEqual(payload["metrics"]["q1_hours_project_oct"], 160.0)
        self.assertEqual(payload["metrics"]["q2_spend_vs_budget"], 250000.0)
        self.assertEqual(payload["metrics"]["q3_milestone_slip_days"], 5)
        self.assertEqual(payload["metrics"]["q4_open_tickets"], 9)
        self.assertEqual(payload["metrics"]["q5_spend_for_code"], 1020000.0)
        self.assertIsNone(payload["metrics"]["q6_stakeholder_score"])

    def test_ask_hours(self):
        out = self.ask("How many hours were booked on NMB-2025 in October 2026?")
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["value"], 160.0)
        self.assertIn("160", out["answer"])
        self.assertTrue(out["trace_id"])

    def test_ask_legacy_spend(self):
        out = self.ask("What is the total spend on PRJ-18 as of 2026-10-31?")
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["value"], 1020000.0)
        self.assertIn("1,020,000", out["answer"])

    def test_ask_open_tickets_for_project(self):
        out = self.ask("How many tickets are open for KEL-2026?")
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["value"], 5)

    def test_unsupported_is_not_hallucinated(self):
        out = self.ask("What is the stakeholder satisfaction score?")
        self.assertEqual(out["status"], "unanswerable")
        self.assertIsNone(out["answer"])
        self.assertIn("stakeholder", out["note"].lower())

    def test_empty_question(self):
        out = self.ask("   ")
        self.assertEqual(out["status"], "unanswerable")
        self.assertIsNone(out["answer"])


if __name__ == "__main__":
    unittest.main()
