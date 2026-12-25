#!/usr/bin/env python3
"""Comprehensive Phase 6 AI Business Assistant test suite.

Validates:
- All 12 mandatory business questions (cross-verified vs independent SQL)
- 18 bonus business questions (Customer, Revenue, Scenarios, Experiment, Forecasting)
- 16 open-ended dataset questions (all user examples + additional dynamic queries)
- Multi-turn follow-up questions using conversation context
- Paraphrased wording producing identical verified SQL numbers
- City, date, month, hour, night/day, and experiment group filters
- Hybrid RAG documentation retrieval
- Strict read-only SQL safety & schema validation
- Off-topic and missing-data honest guardrails
"""

from __future__ import annotations

import json
import sqlite3
import unittest
from pathlib import Path

from src.ai_assistant import ZipptoAIAssistant
from src.sql_safety import SQLValidationError, validate_sql


class TestPhase6AIAssistant(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(".")
        cls.assistant = ZipptoAIAssistant(root_dir=cls.root)
        cls.con = sqlite3.connect("file:database/zippto_mirror.sqlite?mode=ro", uri=True)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.con.close()

    # ------------------------------------------------------------------
    # 1. All 12 Mandatory Business Questions (vs independent SQL!)
    # ------------------------------------------------------------------

    def test_all_12_mandatory_questions_match_independent_sql(self) -> None:
        # Q01
        ind_q01 = self.con.execute(
            "SELECT COUNT(*) FROM fact_orders WHERE is_test=0 AND status='DELIVERED'"
        ).fetchone()[0]
        r01 = self.assistant.ask("How many delivered orders are there after cleaning across all 16 weeks?")
        self.assertEqual(r01["question_id"], "Q01")
        self.assertEqual(r01["rows"][0][2], ind_q01)
        self.assertIn(f"{ind_q01:,}", r01["answer_markdown"])

        # Q02
        ind_q02 = self.con.execute(
            """
            SELECT city, ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv
            FROM v_delivered_with_refunds
            WHERE is_post_launch = 1
            GROUP BY city ORDER BY net_gmv DESC
            """
        ).fetchall()
        r02 = self.assistant.ask("What is the net GMV for each city since the night service launch? Rank the cities.")
        self.assertEqual(r02["question_id"], "Q02")
        self.assertEqual(len(r02["rows"]), 4)
        for i, (city, ngmv) in enumerate(ind_q02):
            self.assertEqual(r02["rows"][i][0], city)
            self.assertAlmostEqual(r02["rows"][i][5], ngmv, places=2)

        # Q03
        ind_q03 = self.con.execute(
            "SELECT ROUND(100.0 * SUM(is_night_order) / COUNT(*), 2) FROM v_delivered_with_refunds WHERE is_post_launch=1"
        ).fetchone()[0]
        r03 = self.assistant.ask("What percentage of total orders were placed during night hours since launch?")
        self.assertEqual(r03["question_id"], "Q03")
        self.assertAlmostEqual(r03["rows"][0][3], ind_q03, places=2)

        # Q04
        ind_q04 = self.con.execute(
            """
            SELECT is_night_order, ROUND(SUM(gmv)/COUNT(*), 2), ROUND(SUM(gmv), 2)
            FROM v_delivered_with_refunds WHERE is_post_launch=1
            GROUP BY is_night_order ORDER BY is_night_order DESC
            """
        ).fetchall()
        r04 = self.assistant.ask("Compare average order value and GMV between night and day.")
        self.assertEqual(r04["question_id"], "Q04")
        self.assertAlmostEqual(r04["rows"][0][3], ind_q04[0][1], places=2)
        self.assertAlmostEqual(r04["rows"][1][3], ind_q04[1][1], places=2)
        self.assertAlmostEqual(r04["rows"][0][2], ind_q04[0][2], places=2)

        # Q05
        ind_q05 = self.con.execute(
            """
            SELECT is_night_order, ROUND(100.0 * SUM(CASE WHEN is_on_time=1 THEN 1 ELSE 0 END)/COUNT(*), 2)
            FROM v_delivered_with_refunds WHERE is_post_launch=1
            GROUP BY is_night_order ORDER BY is_night_order DESC
            """
        ).fetchall()
        r05 = self.assistant.ask("What is the on-time delivery percentage during night vs day?")
        self.assertEqual(r05["question_id"], "Q05")
        self.assertAlmostEqual(r05["rows"][0][3], ind_q05[0][1], places=2)
        self.assertAlmostEqual(r05["rows"][1][3], ind_q05[1][1], places=2)

        # Q06
        fixed = self.con.execute("SELECT SUM(night_store_cost_inr) FROM v_store_night_economics").fetchone()[0]
        ind_n_cm = self.con.execute(
            "SELECT (SUM(net_revenue_cost_sheet - rider_cost - packaging_cost) - ?) / COUNT(*) FROM v_delivered_with_refunds WHERE is_post_launch=1 AND is_night_order=1",
            (fixed,),
        ).fetchone()[0]
        ind_d_cm = self.con.execute(
            "SELECT SUM(net_revenue_cost_sheet - rider_cost - packaging_cost) / COUNT(*) FROM v_delivered_with_refunds WHERE is_post_launch=1 AND is_night_order=0"
        ).fetchone()[0]
        r06 = self.assistant.ask(
            "Compare contribution margin per order between night and day, including rider, packaging and night store operating costs."
        )
        self.assertEqual(r06["question_id"], "Q06")
        self.assertAlmostEqual(r06["rows"][0][8], round(ind_n_cm, 2), places=2)
        self.assertAlmostEqual(r06["rows"][1][8], round(ind_d_cm, 2), places=2)

        # Q07
        ind_q07 = self.con.execute(
            "SELECT city, ROUND(SUM(contribution_margin_cost_sheet)/SUM(delivered_orders), 2) AS cm FROM v_store_night_economics GROUP BY city ORDER BY cm ASC LIMIT 1"
        ).fetchone()
        r07 = self.assistant.ask("Which city has the most negative contribution margin per night order?")
        self.assertEqual(r07["question_id"], "Q07")
        self.assertEqual(r07["rows"][0][0], ind_q07[0])
        self.assertAlmostEqual(r07["rows"][0][9], ind_q07[1], places=2)

        # Q08
        ind_q08 = self.con.execute(
            """
            SELECT ROUND(100.0 * SUM(CASE WHEN c>=2 THEN 1 ELSE 0 END) / COUNT(*), 2)
            FROM (SELECT customer_id, COUNT(*) AS c FROM v_delivered_with_refunds WHERE is_post_launch=1 AND is_night_order=1 GROUP BY customer_id)
            """
        ).fetchone()[0]
        r08 = self.assistant.ask("Among customers who placed at least one night order, what percentage placed two or more night orders?")
        self.assertEqual(r08["question_id"], "Q08")
        self.assertAlmostEqual(r08["rows"][0][2], ind_q08, places=2)

        # Q09
        ind_q09 = self.con.execute(
            """
            SELECT is_night_order, ROUND(100.0 * SUM(refunded_gmv)/SUM(gmv), 2)
            FROM v_delivered_with_refunds WHERE is_post_launch=1
            GROUP BY is_night_order ORDER BY is_night_order DESC
            """
        ).fetchall()
        r09 = self.assistant.ask("Compare refunded GMV as a percentage of GMV during night vs day.")
        self.assertEqual(r09["question_id"], "Q09")
        self.assertAlmostEqual(r09["rows"][0][5], ind_q09[0][1], places=2)
        self.assertAlmostEqual(r09["rows"][1][5], ind_q09[1][1], places=2)

        # Q10
        ind_q10 = self.con.execute(
            "SELECT metric_value FROM audit_phase2_metrics WHERE metric_key='total_duplicate_rows_removed'"
        ).fetchone()[0]
        r10 = self.assistant.ask("How many duplicate order rows were removed during data cleaning?")
        self.assertEqual(r10["question_id"], "Q10")
        self.assertEqual(r10["rows"][0][3], ind_q10)

        # Q11
        ind_q11 = self.con.execute(
            "SELECT metric_value FROM audit_phase2_metrics WHERE metric_key='raw_rows_with_utc_timestamps'"
        ).fetchone()[0]
        r11 = self.assistant.ask("How many raw records contain UTC timestamps?")
        self.assertEqual(r11["question_id"], "Q11")
        self.assertEqual(r11["rows"][0][1], ind_q11)

        # Q12
        ind_q12 = self.con.execute(
            """
            WITH u AS (SELECT customer_id, COUNT(*) AS n FROM v_delivered_with_refunds WHERE is_post_launch=1 AND is_night_order=1 GROUP BY customer_id),
            a AS (SELECT e.experiment_group, SUM(COALESCE(u.n,0))*1.0/COUNT(*) AS r FROM fact_experiment_assignments e LEFT JOIN u ON e.customer_id=u.customer_id GROUP BY e.experiment_group)
            SELECT ROUND(100.0 * ((SELECT r FROM a WHERE experiment_group='free_delivery') - (SELECT r FROM a WHERE experiment_group='control')) / (SELECT r FROM a WHERE experiment_group='control'), 2)
            """
        ).fetchone()[0]
        r12 = self.assistant.ask("Compare night orders per assigned user between treatment and control groups and calculate percentage lift.")
        self.assertEqual(r12["question_id"], "Q12")
        self.assertAlmostEqual(r12["rows"][0][5], ind_q12, places=2)

    # ------------------------------------------------------------------
    # 2. >=15 Bonus Business Questions
    # ------------------------------------------------------------------

    def test_18_bonus_business_questions(self) -> None:
        bonus_questions = [
            ("Do night customers also place orders during the day?", "BONUS_CUST_OVERLAP"),
            ("Which customer segment has the highest order frequency?", "BONUS_CUST_SEG"),
            ("How many customers are night-only customers?", "BONUS_CUST_OVERLAP"),
            ("How many customers are both night and day customers?", "BONUS_CUST_OVERLAP"),
            ("What percentage of night customers are repeat customers?", "Q08"),
            ("Which city has the highest night customer activity?", "BONUS_CITY_NIGHT_CUST"),
            ("Which city generates the highest night revenue?", "BONUS_CITY_PROFIT"),
            ("Which city has the lowest night contribution margin?", "Q07"),
            ("Which hour has the highest night order volume?", "BONUS_PEAK_HOUR"),
            ("Which hour is the most profitable?", "BONUS_HOUR_PROFIT"),
            ("What are the biggest night delivery cost drivers?", "BONUS_COST_DRIVERS"),
            ("What happens if rider costs increase by 10%, 15% or 20%?", "BONUS_RIDER_SCENARIO"),
            ("Is free delivery improving contribution margin?", "BONUS_EXP_CM"),
            ("Does free delivery increase night orders?", "Q12"),
            ("Is the difference between treatment and control statistically significant?", "BONUS_EXP_SIG"),
            ("Which group has higher GMV per assigned user?", "BONUS_EXP_GMV"),
            ("Does free delivery improve repeat ordering?", "BONUS_EXP_REPEAT"),
            ("Are experiment results consistent across cities?", "BONUS_EXP_CITY"),
        ]
        for q, expected_qid in bonus_questions:
            resp = self.assistant.ask(q)
            self.assertEqual(resp["question_id"], expected_qid, msg=f"Failed routing for bonus Q: {q} (got {resp['question_id']})")
            self.assertGreater(len(resp["rows"]), 0, msg=f"Empty rows for bonus Q: {q}")

        # Forecasting bonus questions (4 questions)
        fc_qs = [
            ("What is the expected night order demand for the next four weeks?", "BONUS_FORECAST_4W"),
            ("Which city is expected to have higher demand?", "BONUS_FORECAST_CITY"),
            ("Is night demand increasing or decreasing?", "BONUS_FORECAST_4W"),
            ("How accurate is the forecasting model?", "BONUS_FORECAST_4W"),
        ]
        for q, expected_qid in fc_qs:
            resp = self.assistant.ask(q)
            self.assertEqual(resp["question_id"], expected_qid, msg=f"Failed routing for forecast Q: {q}")
            self.assertEqual(resp["engine_used"], "forecast_engine")
            self.assertGreater(len(resp["rows"]), 0)

    # ------------------------------------------------------------------
    # 3. >=15 Open-Ended Dataset Questions
    # ------------------------------------------------------------------

    def test_16_open_ended_dataset_questions(self) -> None:
        open_qs = [
            "Show the top 10 customers by total orders.",
            "Which city has the highest average order value?",
            "What is the average delivery time by city?",
            "Show orders placed between 1 AM and 3 AM.",
            "Which weekday has the highest order volume?",
            "Compare weekly revenue across all cities.",
            "What percentage of orders were refunded in each city?",
            "Which stores have the highest operating costs?",
            "Show the relationship between order volume and rider cost.",
            "Find customers who ordered at least five times.",
            "Compare night and day performance for Mumbai.",
            "What is the average number of orders per customer?",
            "Show the top five most profitable stores.",
            "Which month had the highest GMV?",
            "Show promo code usage breakdown for NIGHT15 and SAVE15.",
            "Show order status breakdown including cancelled orders.",
        ]
        for q in open_qs:
            resp = self.assistant.ask(q)
            self.assertIn(resp["intent"], ("open_ended_sql", "mandatory", "bonus"), msg=f"Unexpected intent for: {q}")
            self.assertIsNotNone(resp["sql"], msg=f"Expected real SQL for: {q}")
            self.assertGreater(len(resp["rows"]), 0, msg=f"Expected real rows for: {q}")

        # Verify specific open-ended numerical accuracy vs independent SQL
        r_top = self.assistant.ask("Show the top 10 customers by total orders.")
        self.assertEqual(len(r_top["rows"]), 10)
        ind_top1 = self.con.execute(
            "SELECT customer_id, COUNT(*) AS c FROM v_delivered_with_refunds GROUP BY customer_id ORDER BY c DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(r_top["rows"][0][2], ind_top1[1])

        r_hr = self.assistant.ask("Show orders placed between 1 AM and 3 AM.")
        ind_hr_sum = self.con.execute(
            "SELECT COUNT(*) FROM v_delivered_with_refunds WHERE order_hour_ist >= 1 AND order_hour_ist < 3"
        ).fetchone()[0]
        self.assertEqual(sum(r[1] for r in r_hr["rows"]), ind_hr_sum)

        r_top_st = self.assistant.ask("Show the top five most profitable stores.")
        self.assertEqual(len(r_top_st["rows"]), 5)

    # ------------------------------------------------------------------
    # 4. Follow-Up Questions & Paraphrases & Filters
    # ------------------------------------------------------------------

    def test_followup_questions_with_context(self) -> None:
        r1 = self.assistant.ask("What is the net GMV for each city since the night service launch?")
        self.assertEqual(r1["question_id"], "Q02")
        r2 = self.assistant.ask("What about Mumbai?", context_state=r1["context_state"])
        self.assertIn("Mumbai", r2["answer_markdown"])
        self.assertIsNotNone(r2["sql"])
        self.assertGreater(len(r2["rows"]), 0)

        r3 = self.assistant.ask("Compare night orders per assigned user between treatment and control.")
        r4 = self.assistant.ask("Break that down by city", context_state=r3["context_state"])
        self.assertEqual(r4["question_id"], "BONUS_EXP_CITY")
        self.assertEqual(len(r4["rows"]), 4)

        r5 = self.assistant.ask("And is that statistically significant?", context_state=r3["context_state"])
        self.assertEqual(r5["question_id"], "BONUS_EXP_SIG")
        self.assertIn("p =", r5["answer_markdown"])

    def test_paraphrases_produce_identical_numbers(self) -> None:
        p1 = self.assistant.ask("How many duplicate order rows were removed during data cleaning?")
        p2 = self.assistant.ask("Count the duplicates removed in cleaning")
        self.assertEqual(p1["rows"][0][3], p2["rows"][0][3])

        u1 = self.assistant.ask("How many raw records contain UTC timestamps?")
        u2 = self.assistant.ask("How many UTC rows were converted to IST?")
        self.assertEqual(u1["rows"][0][1], u2["rows"][0][1])

    def test_filtered_queries(self) -> None:
        r_city_mo = self.assistant.ask("How many delivered orders were there in Bengaluru in October?")
        ind_val = self.con.execute(
            "SELECT COUNT(*) FROM v_delivered_with_refunds WHERE city='Bengaluru' AND SUBSTR(order_date_ist, 1, 7)='2026-10'"
        ).fetchone()[0]
        self.assertEqual(r_city_mo["rows"][0][0], ind_val)

        r_grp = self.assistant.ask("How many delivered night orders were in the free_delivery group in Gurugram?")
        ind_g = self.con.execute(
            "SELECT COUNT(*) FROM v_delivered_with_refunds WHERE is_night_order=1 AND experiment_group='free_delivery' AND city='Gurugram'"
        ).fetchone()[0]
        self.assertEqual(r_grp["rows"][0][0], ind_g)

    # ------------------------------------------------------------------
    # 5. Hybrid RAG Documentation Retrieval
    # ------------------------------------------------------------------

    def test_hybrid_rag_documentation_queries(self) -> None:
        r = self.assistant.ask("How is Net Revenue defined and what is the formula?")
        self.assertEqual(r["intent"], "documentation")
        self.assertEqual(r["engine_used"], "hybrid_rag")
        self.assertGreater(len(r["rag_citations"]), 0)

    # ------------------------------------------------------------------
    # 6. SQL Safety & Injection Guardrails
    # ------------------------------------------------------------------

    def test_sql_safety_blocks_mutations_and_hallucinations(self) -> None:
        schema = self.assistant.schema
        bad_queries = [
            "DROP TABLE fact_orders",
            "DELETE FROM fact_orders WHERE 1=1",
            "INSERT INTO dim_stores VALUES ('S99','Mumbai',1)",
            "UPDATE fact_orders SET gmv = 0",
            "PRAGMA table_info(fact_orders)",
            "SELECT * FROM fact_orders; DROP TABLE fact_orders",
            "SELECT * FROM sqlite_master",
            "SELECT * FROM non_existent_table",
            "SELECT fake_column FROM fact_orders WHERE fake_column = 1",
            "SELECT o.bogus_col FROM fact_orders o",
        ]
        for q in bad_queries:
            with self.assertRaises(SQLValidationError, msg=f"Should have blocked: {q}"):
                validate_sql(q, schema)

        # Legitimate query with string literal containing keyword-like word should pass
        safe = validate_sql("SELECT COUNT(*) AS cnt FROM fact_orders WHERE status = 'CANCELLED'", schema)
        self.assertIn("LIMIT", safe)

    # ------------------------------------------------------------------
    # 7. Off-Topic & Missing-Data Guardrails
    # ------------------------------------------------------------------

    def test_unsupported_and_missing_data_guardrails(self) -> None:
        off_topic = [
            "What is the weather forecast in Delhi tomorrow?",
            "Tell me a funny joke about cats.",
            "What is Bitcoin price right now?",
        ]
        for q in off_topic:
            r = self.assistant.ask(q)
            self.assertEqual(r["intent"], "unsupported_offtopic", msg=f"Failed off-topic check: {q}")
            self.assertIsNone(r["sql"])

        missing_data = [
            "What are the phone numbers and email addresses of top customers?",
            "Which product SKU sells the most at midnight?",
            "What percentage of customers paid via UPI vs credit card?",
            "What is the average star rating and rider tip at night?",
        ]
        for q in missing_data:
            r = self.assistant.ask(q)
            self.assertEqual(r["intent"], "unsupported_missing_data", msg=f"Failed missing-data check: {q}")
            self.assertIsNone(r["sql"])


if __name__ == "__main__":
    unittest.main()
