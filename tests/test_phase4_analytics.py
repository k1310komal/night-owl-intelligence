#!/usr/bin/env python3
"""Automated Phase 4 unit tests covering unit economics, customer analytics,
statistical helpers, experiment logic, scenarios, and Phase 3 reconciliation.
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from pathlib import Path

from src.customer_analytics import analyze_customers
from src.scenario_analysis import run_scenarios
from src.statistical_analysis import (
    bootstrap_diff_ci,
    srm_chi_square,
    standardized_mean_diff,
    two_proportion_z_test,
    welch_test_from_samples,
)
from src.unit_economics import compute_segment_economics, compute_store_night_spine_metrics


class TestPhase4MathAndEdgeCases(unittest.TestCase):
    def test_contribution_margin_no_double_counting(self) -> None:
        orders = [
            {"order_id": "O1", "gmv": "500", "discount": "50", "delivery_fee": "25", "net_revenue": "124", "rider_cost": "58", "packaging_cost": "7"},
        ]
        # 0.22*(500-50)+25 = 124; cm_pre = 124-58-7 = 59; cm = 59 - 2300 = -2241
        res = compute_segment_economics(orders, fixed_store_cost=2300.0, refund_by_order={"O1": 100.0})
        self.assertEqual(res["contribution_margin"], -2241.0)
        self.assertEqual(res["cm_refund_margin_adj"], -2263.0)  # -2241 - 0.22*100
        self.assertEqual(res["refund_rate_pct"], 20.0)

    def test_zero_order_store_night_retained(self) -> None:
        spine = [
            {"store_id": "S1", "city": "Bengaluru", "night_date_ist": "2026-09-28", "night_store_cost": "2300"},
            {"store_id": "S1", "city": "Bengaluru", "night_date_ist": "2026-09-29", "night_store_cost": "2300"},
        ]
        orders = [
            {"order_id": "O1", "store_id": "S1", "order_date_ist": "2026-09-28", "net_revenue": "120", "rider_cost": "58", "packaging_cost": "7"},
        ]
        res = compute_store_night_spine_metrics(spine, orders)
        self.assertEqual(res["total_store_nights"], 2)
        self.assertEqual(res["zero_order_store_nights"], 1)
        self.assertEqual(res["total_fixed_store_cost"], 4600.0)
        self.assertEqual(res["total_contribution_margin"], -4545.0)
        self.assertIsNone(res["store_night_records"][1]["allocated_cost_per_order"])

    def test_customer_segmentation_and_cohorts(self) -> None:
        ords = [
            {"customer_id": "C1", "is_post_launch": "True", "is_night_order": "True", "order_date_ist": "2026-09-28", "gmv": "500", "experiment_group": "control"},
            {"customer_id": "C1", "is_post_launch": "True", "is_night_order": "True", "order_date_ist": "2026-10-05", "gmv": "400", "experiment_group": "control"},
            {"customer_id": "C1", "is_post_launch": "True", "is_night_order": "False", "order_date_ist": "2026-10-06", "gmv": "600", "experiment_group": "control"},
            {"customer_id": "C2", "is_post_launch": "True", "is_night_order": "True", "order_date_ist": "2026-09-29", "gmv": "300", "experiment_group": "free_delivery"},
            {"customer_id": "C3", "is_post_launch": "True", "is_night_order": "False", "order_date_ist": "2026-09-30", "gmv": "700", "experiment_group": "free_delivery"},
        ]
        res = analyze_customers(ords, launch_date=date(2026, 9, 28))
        seg = res["segments_post_launch"]
        self.assertEqual(seg["night_only_customers"], 1)
        self.assertEqual(seg["day_only_customers"], 1)
        self.assertEqual(seg["both_day_and_night_customers"], 1)
        self.assertEqual(seg["night_repeat_rate_pct"], 50.0)
        self.assertEqual(res["gmv_concentration"]["repeat_night_gmv_share_pct"], 75.0)
        self.assertEqual(res["cohort_retention_weekly"][0]["W1_pct"], 50.0)

    def test_stat_helpers(self) -> None:
        srm = srm_chi_square(500, 500)
        self.assertTrue(srm["srm_passed"])
        self.assertEqual(srm["chi2"], 0.0)
        smd = standardized_mean_diff(10.0, 4.0, 12.0, 4.0)
        self.assertAlmostEqual(smd, 1.0, places=4)
        zp = two_proportion_z_test(1000, 200, 1000, 260)
        self.assertTrue(zp["significant_at_05"])
        wt = welch_test_from_samples([1.0, 2.0, 3.0, 2.0], [4.0, 5.0, 6.0, 5.0])
        self.assertAlmostEqual(wt["abs_diff"], 3.0, places=4)
        bs = bootstrap_diff_ci([1.0, 1.0, 2.0, 2.0], [4.0, 4.0, 5.0, 5.0], n_boot=100, seed=1)
        self.assertGreater(bs["boot_ci_low"], 0.0)

    def test_rider_cost_scenarios(self) -> None:
        actual = {
            "delivered_orders": 100,
            "net_revenue_cost_sheet": 12000.0,
            "rider_cost": 5000.0,
            "packaging_cost": 700.0,
            "store_operating_cost": 10000.0,
            "delivery_fees": 1250.0,
        }
        sc = run_scenarios(actual, total_store_nights=10)
        r10 = next(x for x in sc["rider_cost_scenarios"] if "+10%" in x["scenario"])
        self.assertEqual(r10["incremental_cost"], 500.0)
        self.assertEqual(r10["contribution_margin"], -4200.0)


class TestPhase4RealOutputsAndReconciliation(unittest.TestCase):
    def test_phase4_report_and_reconciliation_all_pass(self) -> None:
        p = Path("reports/phase4/PHASE4_ANALYTICS.json")
        self.assertTrue(p.exists(), "Run scripts/run_phase4_analytics.py first")
        data = json.loads(p.read_text(encoding="utf-8"))
        for r in data["reconciliation_vs_phase3"]:
            self.assertEqual(r["status"], "PASS", f"Reconciliation failed: {r}")
        self.assertEqual(data["experiment_analysis"]["population"]["total_assigned"], 42000)
        self.assertEqual(data["experiment_analysis"]["population"]["duplicate_assignment_rows"], 0)
        self.assertTrue(Path("reports/phase4/PHASE4_REPORT.md").exists())
        self.assertTrue(Path("dashboard/charts.py").exists())


if __name__ == "__main__":
    unittest.main()
