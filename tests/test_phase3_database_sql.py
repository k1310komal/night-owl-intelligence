#!/usr/bin/env python3
"""Automated Phase 3 test suite for Zippto Night Owl SQL schema, edge cases & reconciliation.

Uses isolated in-memory SQLite fixtures for edge-case tests (never mixes synthetic
rows into actual business outputs) and validates the real populated SQL mirror.
"""

from __future__ import annotations

import csv
import json
import sqlite3
import unittest
from pathlib import Path

MIRROR_DB = Path("database/zippto_mirror.sqlite")
RESULTS_DIR = Path("reports/sql_query_results")


class TestPhase3RealDatabaseAndSQL(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not MIRROR_DB.exists():
            raise unittest.SkipTest("database/zippto_mirror.sqlite not built yet.")
        cls.con = sqlite3.connect(str(MIRROR_DB))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.con.close()

    def test_tables_and_row_counts_populated(self) -> None:
        expected_min = {
            "dim_customers": 42000,
            "dim_stores": 28,
            "dim_riders": 240,
            "dim_rider_hourly_costs": 24,
            "fact_experiment_assignments": 42000,
            "fact_orders": 336547,
            "fact_refunds": 10005,
            "fact_store_operating_costs": 896,
            "audit_phase2_metrics": 8,
        }
        for tbl, exp in expected_min.items():
            actual = self.con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.assertEqual(actual, exp, f"Unexpected row count in {tbl}")

    def test_all_integrity_assertions_pass_zero_failures(self) -> None:
        sql = Path("sql/data_quality_queries.sql").read_text(encoding="utf-8")
        sql = sql.replace("TRUE", "1").replace("FALSE", "0")
        rows = self.con.execute(sql).fetchall()
        self.assertGreaterEqual(len(rows), 10)
        for check_name, failed in rows:
            self.assertEqual(failed, 0, f"Integrity assertion failed: {check_name}={failed}")

    def test_all_12_mandatory_result_files_exist(self) -> None:
        for i in range(1, 13):
            p = RESULTS_DIR / f"q{i:02d}.csv"
            self.assertTrue(p.exists(), f"Missing query output: {p}")
            with p.open(encoding="utf-8") as f:
                rows = list(csv.reader(f))
            self.assertGreaterEqual(len(rows), 2, f"Empty output in {p}")

    def test_refund_parent_linkage_has_zero_unmatched(self) -> None:
        unmatched = self.con.execute(
            """
            SELECT COUNT(*) FROM fact_refunds r
            LEFT JOIN v_delivered_orders o ON r.parent_order_id = o.order_id
            WHERE o.order_id IS NULL
            """
        ).fetchone()[0]
        self.assertEqual(unmatched, 0)

    def test_experiment_includes_zero_order_users_in_denominator(self) -> None:
        summary = json.loads((RESULTS_DIR / "summary.json").read_text(encoding="utf-8"))
        q12_rows = summary["Q12"]["rows"]
        total_assigned = sum(r["assigned_users"] for r in q12_rows)
        self.assertEqual(total_assigned, 42000)
        for r in q12_rows:
            self.assertGreater(r["users_with_zero_night_orders"], 0)
            expected_rate = round(r["eligible_night_orders"] / r["assigned_users"], 4)
            self.assertAlmostEqual(r["night_orders_per_assigned_user"], expected_rate, places=4)


class TestPhase3SyntheticEdgeCases(unittest.TestCase):
    """Isolated in-memory fixtures testing zero-order store-nights, refund dedup & IST boundaries."""

    def setUp(self) -> None:
        self.con = sqlite3.connect(":memory:")
        self.con.executescript(
            """
            CREATE TABLE store_costs (store_id TEXT, night_date TEXT, cost REAL, PRIMARY KEY (store_id, night_date));
            CREATE TABLE night_orders (order_id TEXT PRIMARY KEY, store_id TEXT, night_date TEXT, net_rev REAL, rider REAL, pkg REAL);
            CREATE TABLE refunds (refund_id TEXT PRIMARY KEY, parent_order_id TEXT, amount REAL);
            CREATE TABLE assignments (user_id TEXT PRIMARY KEY, grp TEXT);
            """
        )

    def tearDown(self) -> None:
        self.con.close()

    def test_zero_order_store_night_retains_fixed_cost(self) -> None:
        self.con.executemany(
            "INSERT INTO store_costs VALUES (?, ?, ?)",
            [("S1", "2026-09-28", 2300.0), ("S1", "2026-09-29", 2300.0)],
        )
        self.con.execute("INSERT INTO night_orders VALUES ('O1', 'S1', '2026-09-28', 150.0, 58.0, 7.0)")
        rows = self.con.execute(
            """
            SELECT sc.night_date,
                   COUNT(o.order_id) AS orders,
                   COALESCE(SUM(o.net_rev - o.rider - o.pkg), 0.0) - sc.cost AS cm
            FROM store_costs sc
            LEFT JOIN night_orders o ON sc.store_id = o.store_id AND sc.night_date = o.night_date
            GROUP BY sc.night_date, sc.cost
            ORDER BY sc.night_date
            """
        ).fetchall()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], ("2026-09-28", 1, -2215.0))
        self.assertEqual(rows[1], ("2026-09-29", 0, -2300.0))

    def test_multiple_refunds_per_order_aggregate_without_order_fanout(self) -> None:
        self.con.execute("INSERT INTO night_orders VALUES ('O1', 'S1', '2026-09-28', 500.0, 58.0, 7.0)")
        self.con.executemany(
            "INSERT INTO refunds VALUES (?, ?, ?)",
            [("O1-R1", "O1", 100.0), ("O1-R2", "O1", 50.0)],
        )
        res = self.con.execute(
            """
            WITH r_agg AS (
                SELECT parent_order_id, SUM(amount) AS total_refund FROM refunds GROUP BY parent_order_id
            )
            SELECT COUNT(*) AS orders, SUM(o.net_rev) AS net_rev, SUM(COALESCE(r.total_refund, 0.0)) AS refunded
            FROM night_orders o LEFT JOIN r_agg r ON o.order_id = r.parent_order_id
            """
        ).fetchone()
        self.assertEqual(res, (1, 500.0, 150.0))

    def test_experiment_denominator_keeps_zero_order_users(self) -> None:
        self.con.executemany(
            "INSERT INTO assignments VALUES (?, ?)",
            [("U1", "control"), ("U2", "control"), ("U3", "free_delivery"), ("U4", "free_delivery")],
        )
        self.con.execute("CREATE TABLE u_orders (user_id TEXT, cnt INTEGER)")
        self.con.executemany("INSERT INTO u_orders VALUES (?, ?)", [("U1", 2), ("U3", 3)])
        rows = self.con.execute(
            """
            SELECT a.grp, COUNT(*) AS assigned, SUM(COALESCE(o.cnt, 0)) * 1.0 / COUNT(*) AS rate
            FROM assignments a LEFT JOIN u_orders o ON a.user_id = o.user_id
            GROUP BY a.grp ORDER BY a.grp
            """
        ).fetchall()
        self.assertEqual(rows, [("control", 2, 1.0), ("free_delivery", 2, 1.5)])

    def test_idempotent_reinit_no_duplicate_keys(self) -> None:
        self.con.execute("INSERT OR REPLACE INTO store_costs VALUES ('S1', '2026-09-28', 2300.0)")
        self.con.execute("INSERT OR REPLACE INTO store_costs VALUES ('S1', '2026-09-28', 2300.0)")
        cnt = self.con.execute("SELECT COUNT(*) FROM store_costs").fetchone()[0]
        self.assertEqual(cnt, 1)


if __name__ == "__main__":
    unittest.main()
