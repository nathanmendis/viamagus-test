"""Tests for the pandas data layer and deterministic metrics."""
from __future__ import annotations

import unittest

from src import metrics
from src.data import load_dataset
from src.errors import Unanswerable


class MetricsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_dataset()

    def test_duplicate_bookings_are_dropped(self):
        # 189 raw rows in the pack, 4 duplicate booking groups -> 185.
        self.assertEqual(len(self.ds.timesheets), 185)

    def test_legacy_code_map(self):
        self.assertEqual(self.ds.code_map.get("PRJ-18"), "ATL-2024")

    def test_october_hours_nmb_after_dedupe(self):
        result = metrics.hours_in_window(
            self.ds, project="NMB-2025", start="2026-10-01", end="2026-10-31"
        )
        self.assertEqual(result.value, 160.0)
        self.assertEqual(result.details["rows"], 35)

    def test_day_unit_is_eight_hours(self):
        # E15 booked 1 day on 2026-10-13 -> 8 hours, not 1.
        result = metrics.hours_in_window(
            self.ds, project="NMB-2025", start="2026-10-13", end="2026-10-13"
        )
        self.assertGreaterEqual(result.value, 8.0)

    def test_hrb_spend_vs_budget_uses_october_budget_version(self):
        result = metrics.spend_vs_budget(self.ds, project="HRB-2025", as_of="2026-10-31")
        self.assertEqual(result.value, 250000.0)  # over budget
        self.assertEqual(result.details["spend_inr"], 1650000.0)
        self.assertEqual(result.details["budget_inr"], 1400000.0)
        self.assertEqual(result.details["budget_version"], 2)

    def test_future_rows_are_excluded_from_as_of_spend(self):
        # Four November bookings exist; HRB must stay at 1.65M as of 31 Oct.
        result = metrics.spend_vs_budget(self.ds, project="HRB-2025", as_of="2026-10-31")
        self.assertEqual(result.details["spend_inr"], 1650000.0)

    def test_nmb_budget_v2_not_in_force_on_31_oct(self):
        result = metrics.spend_vs_budget(self.ds, project="NMB-2025", as_of="2026-10-31")
        self.assertEqual(result.details["budget_inr"], 900000.0)

    def test_milestone_slip_uses_v1_planned_date(self):
        self.assertEqual(metrics.milestone_slip(self.ds, "MS01").value, 14)
        self.assertEqual(metrics.milestone_slip(self.ds, "MS09").value, 3)
        self.assertEqual(metrics.milestone_slip(self.ds, "MS06").value, 5)

    def test_open_tickets_last_event_wins(self):
        all_open = metrics.open_tickets(self.ds, project=None, as_of="2026-10-31")
        self.assertEqual(all_open.value, 9)

        kel = metrics.open_tickets(self.ds, project="KEL-2026", as_of="2026-10-31")
        self.assertEqual(kel.value, 5)

        # K-107 is opened on 28 Oct and closed on 1 Nov: still open on 31 Oct.
        ids = [t["ticket_id"] for t in kel.details["tickets"]]
        self.assertIn("K-107", ids)

    def test_legacy_code_spend_rolls_up(self):
        result = metrics.spend_for_code(self.ds, code="PRJ-18", as_of="2026-10-31")
        self.assertEqual(result.value, 1020000.0)
        self.assertEqual(result.details["canonical_project"], "ATL-2024")
        self.assertEqual(result.details["literal_code_spend_inr"], 220000.0)
        self.assertTrue(result.details["alias_applied"])

    def test_unknown_project_is_unanswerable_not_zero(self):
        with self.assertRaises(Unanswerable):
            metrics.spend_vs_budget(self.ds, project="ZZZ-9999", as_of="2026-10-31")


if __name__ == "__main__":
    unittest.main()
