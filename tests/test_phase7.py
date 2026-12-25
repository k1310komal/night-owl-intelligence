#!/usr/bin/env python3
"""Phase 7 automated test suite covering all 12 verification areas:
1. Forecast generation (28-day horizon, 90% intervals)
2. Chronological time-based validation (no random split)
3. MAE, RMSE, MAPE calculation accuracy
4. City-wise forecasts (all 4 cities)
5. Scenario 1: Rider cost increase (+10%, +15%, +20%)
6. Scenarios 2 & 3: Order growth (+5/+10/+20%) and decline (-5/-10/-20%)
7. Scenario 4: Delivery fee & discount changes revenue/CM math
8. AI insight accuracy & 5-part structure (9 insights)
9. AI Assistant recommendation & CFO routing
10. PDF generation & valid PDF binary structure (%PDF-1.4 / %%EOF)
11. Numerical consistency vs SQLite mirror and Phase 3/4 outputs
12. Streamlit dashboard & React integration wiring
"""

from __future__ import annotations

import json
import sqlite3
import unittest
from pathlib import Path

from dashboard import PAGE_NAMES, load_json_safe
from src.ai_assistant import ZipptoAIAssistant
from src.phase7_analytics import run_phase7_forecasting


class TestPhase7Analytics(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(".")
        cls.p7_path = cls.root / "reports/phase7/PHASE7_ANALYTICS.json"
        cls.p7 = json.loads(cls.p7_path.read_text(encoding="utf-8"))
        cls.p4 = json.loads((cls.root / "reports/phase4/PHASE4_ANALYTICS.json").read_text(encoding="utf-8"))
        cls.p3 = json.loads((cls.root / "reports/sql_query_results/summary.json").read_text(encoding="utf-8"))
        cls.assistant = ZipptoAIAssistant(root_dir=cls.root)

    def test_01_forecast_generation(self) -> None:
        ov = self.p7["forecasting"]["overall"]
        self.assertTrue(ov["supported"])
        fc = ov["daily_forecast"]
        self.assertEqual(len(fc), 28)
        self.assertEqual(fc[0]["date"], "2026-11-23")
        self.assertEqual(fc[-1]["date"], "2026-12-20")
        total = sum(r["predicted_orders"] for r in fc)
        self.assertAlmostEqual(total, ov["forecast_28d_total"], delta=2.0)
        for row in fc:
            self.assertGreater(row["predicted_orders"], 0)
            self.assertLessEqual(row["lower_90"], row["predicted_orders"])
            self.assertGreaterEqual(row["upper_90"], row["predicted_orders"])

    def test_02_chronological_validation_no_random_split(self) -> None:
        ov = self.p7["forecasting"]["overall"]
        method = ov["validation_method"].lower()
        self.assertIn("chronological", method)
        self.assertIn("no random split", method)
        bt = ov["backtest_actual_vs_predicted"]
        self.assertEqual(len(bt), 14)
        bt_dates = [b["date"] for b in bt]
        self.assertEqual(bt_dates, sorted(bt_dates))
        # Ensure test window starts strictly after 42-day training end (2026-11-08)
        self.assertEqual(bt_dates[0], "2026-11-09")
        self.assertEqual(bt_dates[-1], "2026-11-22")

    def test_03_mae_rmse_mape_accuracy(self) -> None:
        ov = self.p7["forecasting"]["overall"]
        models = ov["models_compared"]
        self.assertGreaterEqual(len(models), 3)
        # Winner must have minimum RMSE among compared models
        min_rmse = min(m["rmse"] for m in models)
        self.assertEqual(ov["selected_model_rmse"], min_rmse)
        # Recompute MAE/RMSE/MAPE directly from backtest actual vs predicted
        bt = ov["backtest_actual_vs_predicted"]
        n = len(bt)
        mae = sum(abs(b["actual"] - b["predicted"]) for b in bt) / n
        rmse = (sum((b["actual"] - b["predicted"]) ** 2 for b in bt) / n) ** 0.5
        mape = sum(abs(b["actual"] - b["predicted"]) / b["actual"] for b in bt if b["actual"] > 0) * 100.0 / n
        self.assertAlmostEqual(mae, ov["selected_model_mae"], delta=0.15)
        self.assertAlmostEqual(rmse, ov["selected_model_rmse"], delta=0.15)
        self.assertAlmostEqual(mape, ov["selected_model_mape_pct"], delta=0.15)

    def test_04_city_wise_forecasts(self) -> None:
        by_city = self.p7["forecasting"]["by_city"]
        for city in ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad"):
            self.assertIn(city, by_city)
            s = by_city[city]
            self.assertTrue(s["supported"])
            self.assertEqual(len(s["daily_forecast"]), 28)
            self.assertGreater(s["forecast_28d_total"], 0)
            self.assertGreater(s["selected_model_rmse"], 0)
            self.assertGreaterEqual(len(s["models_compared"]), 3)

    def test_05_rider_cost_scenarios(self) -> None:
        b = self.p7["scenarios"]["baseline"]
        rows = self.p7["scenarios"]["rider_cost_increase"]
        self.assertEqual(len(rows), 4)
        self.assertTrue(rows[0]["is_actual"])
        for row, pct in zip(rows[1:], (10, 15, 20)):
            self.assertFalse(row["is_actual"])
            expected_rider = round(b["rider_cost"] * (1 + pct / 100.0), 2)
            expected_cm = round(b["net_revenue"] - expected_rider - b["packaging_cost"] - b["fixed_store_cost"], 2)
            self.assertAlmostEqual(row["rider_cost"], expected_rider, delta=0.05)
            self.assertAlmostEqual(row["contribution_margin"], expected_cm, delta=0.05)
            self.assertLess(row["contribution_margin"], b["contribution_margin"])

    def test_06_order_growth_and_decline_scenarios(self) -> None:
        b = self.p7["scenarios"]["baseline"]
        growth = self.p7["scenarios"]["order_growth"]
        decline = self.p7["scenarios"]["order_decline"]
        self.assertEqual(len(growth), 4)
        self.assertEqual(len(decline), 3)
        # Higher volume with positive pre-store CM must improve total night CM vs baseline
        self.assertGreater(growth[3]["contribution_margin"], b["contribution_margin"])
        # Lower volume must worsen total night CM vs baseline
        self.assertLess(decline[2]["contribution_margin"], b["contribution_margin"])
        # Fixed store cost remains constant across both growth and decline
        for r in growth + decline:
            self.assertEqual(r["fixed_store_cost"], b["fixed_store_cost"])

    def test_07_fee_and_discount_scenario_math(self) -> None:
        b = self.p7["scenarios"]["baseline"]
        rows = self.p7["scenarios"]["fee_and_discount_changes"]
        self.assertEqual(len(rows), 5)
        for r in rows:
            expected_cm = round(r["expected_revenue"] - r["total_operating_costs"], 2)
            self.assertAlmostEqual(r["contribution_margin"], expected_cm, delta=0.05)
            expected_total_cost = round(r["rider_cost"] + r["packaging_cost"] + r["fixed_store_cost"], 2)
            self.assertAlmostEqual(r["total_operating_costs"], expected_total_cost, delta=0.05)
        # Eliminating free delivery should improve CM vs baseline; 100% free delivery should worsen it
        self.assertGreater(rows[1]["contribution_margin"], b["contribution_margin"])
        self.assertLess(rows[4]["contribution_margin"], b["contribution_margin"])

    def test_08_ai_insights_structure_and_accuracy(self) -> None:
        insights = self.p7["insights"]
        self.assertEqual(len(insights), 9)
        required_keys = {
            "id",
            "category",
            "finding",
            "supporting_evidence",
            "business_impact",
            "suggested_action",
            "limitation",
        }
        for ins in insights:
            self.assertTrue(required_keys.issubset(ins.keys()))
            for k in required_keys:
                self.assertTrue(str(ins[k]).strip(), f"Empty {k} in {ins.get('id')}")
        joined = " ".join(i["finding"] + " " + i["supporting_evidence"] for i in insights)
        self.assertIn("Bengaluru", joined)
        self.assertIn("Hyderabad", joined)
        self.assertIn("Holt-Winters Seasonal ETS", joined)
        self.assertIn("13,926", joined)

    def test_09_chatbot_recommendation_routing(self) -> None:
        prompts = [
            ("Should Zippto continue midnight delivery?", "CONDITIONAL CONTINUE"),
            ("Which city should receive more investment?", "Bengaluru"),
            ("Should free delivery continue?", "free delivery"),
            ("How can night delivery costs be reduced?", "rider"),
            ("Which operating hours should be optimized?", "00:00"),
            ("What should management prioritize next month?", "Bengaluru"),
            ("Show the CFO summary.", "13,926"),
            ("Compare forecasting models and validation accuracy.", "Holt-Winters Seasonal ETS"),
        ]
        for q, expected_token in prompts:
            res = self.assistant.ask(q)
            self.assertIn(
                expected_token.lower(),
                res["answer_markdown"].lower(),
                f"Prompt '{q}' missing '{expected_token}' in reply: {res['answer_markdown'][:200]}",
            )
            self.assertTrue(res["sources"], f"Missing sources for '{q}'")

    def test_10_pdf_reports_valid_binary(self) -> None:
        for fname in (
            "reports/phase7/Zippto_Executive_Summary_Report.pdf",
            "reports/phase7/Zippto_Detailed_Analytics_Report.pdf",
        ):
            p = self.root / fname
            self.assertTrue(p.exists(), f"Missing PDF: {fname}")
            raw = p.read_bytes()
            self.assertGreater(len(raw), 5000)
            self.assertTrue(raw.startswith(b"%PDF-1.4"), f"{fname} missing %PDF-1.4 header")
            self.assertIn(b"%%EOF", raw[-64:], f"{fname} missing %%EOF trailer")

    def test_11_numerical_consistency_with_sqlite_and_phase3_4(self) -> None:
        con = sqlite3.connect(self.root / "database/zippto_mirror.sqlite")
        try:
            night_orders = con.execute(
                "SELECT COUNT(*) FROM v_delivered_with_refunds WHERE is_post_launch = 1 AND is_night_order = 1"
            ).fetchone()[0]
            store_nights = con.execute("SELECT COUNT(*) FROM v_store_night_economics").fetchone()[0]
            fixed_cost = con.execute("SELECT SUM(night_store_cost_inr) FROM v_store_night_economics").fetchone()[0]
        finally:
            con.close()

        b = self.p7["scenarios"]["baseline"]
        self.assertEqual(b["night_orders"], night_orders)
        self.assertEqual(b["store_nights"], store_nights)
        self.assertAlmostEqual(b["fixed_store_cost"], fixed_cost, delta=0.01)
        self.assertEqual(self.p3["Q01"]["rows"][0]["delivered_orders"], 316981)
        p4_sns = self.p4["store_night_summary"]
        self.assertEqual(b["store_nights"], p4_sns["total_store_nights"])
        self.assertEqual(b["night_orders"], sum(w["night_orders"] for w in p4_sns["weekly_trend"]))
        self.assertAlmostEqual(
            b["contribution_margin"],
            p4_sns["total_contribution_margin"],
            delta=0.05,
        )
        # Verify reproducible function call matches saved JSON headline
        recomputed = run_phase7_forecasting(root_dir=self.root)
        self.assertEqual(
            recomputed["overall"]["selected_model"],
            self.p7["forecasting"]["overall"]["selected_model"],
        )

    def test_12_dashboard_and_frontend_integration(self) -> None:
        self.assertEqual(len(PAGE_NAMES), 8)
        dash_txt = (self.root / "dashboard.py").read_text(encoding="utf-8")
        app_txt = (self.root / "app.py").read_text(encoding="utf-8")
        self.assertIn("PHASE7_REPORT_PATH", dash_txt)
        self.assertIn("Zippto_Executive_Summary_Report.pdf", dash_txt)
        self.assertIn("Phase 7", app_txt)
        self.assertTrue((self.root / "src/components/Phase7View.tsx").exists())
        self.assertIn("Phase7View", (self.root / "src/App.tsx").read_text(encoding="utf-8"))
        self.assertTrue(bool(load_json_safe(self.p7_path)))


if __name__ == "__main__":
    unittest.main()
