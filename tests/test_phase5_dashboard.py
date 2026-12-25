#!/usr/bin/env python3
"""Automated Phase 5 tests validating dashboard modules, 8 pages, filters,
4-week forecast math on real data, zero-order store cost preservation, and KPI parity.
"""

from __future__ import annotations

import csv
import json
import unittest
from collections import Counter
from pathlib import Path

from dashboard import (
    PAGE_NAMES,
    compute_4week_forecast,
    compute_night_store_cost_for_filter,
    format_inr,
    load_json_safe,
)


class TestPhase5Dashboard(unittest.TestCase):
    def test_all_eight_pages_defined(self) -> None:
        expected = [
            "Executive Overview",
            "Data Quality",
            "Orders & Revenue",
            "Unit Economics",
            "Customer Analytics",
            "Experiment Analysis",
            "Demand Forecasting",
            "AI Business Assistant",
        ]
        self.assertEqual(PAGE_NAMES, expected)

    def test_app_and_dashboard_files_present_and_live_assistant_wired(self) -> None:
        app_txt = Path("app.py").read_text(encoding="utf-8")
        dash_txt = Path("dashboard.py").read_text(encoding="utf-8")
        self.assertIn("streamlit", app_txt)
        self.assertIn("Clear Filters", app_txt)
        self.assertIn("ZipptoAIAssistant", dash_txt)
        self.assertIn("render_ai_assistant", app_txt)

    def test_real_4week_forecast_runs_on_actual_daily_history(self) -> None:
        daily: Counter[str] = Counter()
        with Path("data/processed/cleaned_delivered_orders.csv").open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["is_post_launch"] == "True" and r["is_night_order"] == "True":
                    daily[r["order_date_ist"]] += 1
        fc = compute_4week_forecast(sorted(daily.items()), horizon_days=28)
        self.assertEqual(len(fc), 28)
        self.assertEqual(fc[0]["date"], "2026-11-23")
        self.assertEqual(fc[-1]["date"], "2026-12-20")
        for row in fc:
            self.assertGreater(row["predicted_orders"], 0)
            self.assertLessEqual(row["lower_90"], row["predicted_orders"])
            self.assertGreaterEqual(row["upper_90"], row["predicted_orders"])

    def test_store_cost_filter_preserves_full_spine(self) -> None:
        with Path("data/processed/store_night_unit_economics.csv").open(encoding="utf-8") as f:
            spine = list(csv.DictReader(f))
        full_cost = compute_night_store_cost_for_filter(
            spine, "2026-09-28", "2026-11-22", ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
        )
        self.assertEqual(full_cost, 2060800.0)
        ben_cost = compute_night_store_cost_for_filter(spine, "2026-09-28", "2026-11-22", ["Bengaluru"])
        self.assertEqual(ben_cost, 515200.0)

    def test_loaded_reports_match_phase3_and_phase4(self) -> None:
        p3 = load_json_safe(Path("reports/sql_query_results/summary.json"))
        p4 = load_json_safe(Path("reports/phase4/PHASE4_ANALYTICS.json"))
        self.assertEqual(p3["Q01"]["rows"][0]["delivered_orders"], 316981)
        self.assertEqual(p4["experiment_analysis"]["population"]["total_assigned"], 42000)
        self.assertEqual(format_inr(-631513.38, True), "-₹6.32 L")

    def test_styles_css_light_saas_navy_sidebar(self) -> None:
        css = Path("assets/styles.css").read_text(encoding="utf-8")
        self.assertIn("#F8FAFC", css)
        self.assertIn("#0F172A", css)


if __name__ == "__main__":
    unittest.main()
