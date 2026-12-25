"""Automated unit tests for Phase 2 data cleaning, timestamp, and validation logic.

Uses synthetic unit-test fixtures strictly inside temporary memory/dirs to verify
edge-case logic — NEVER writes to data/raw/ or reports fabricated business stats.
Runnable directly via: python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src.city_standardization import standardize_cities_records
from src.data_cleaning import (
    aggregate_refunds_by_order,
    deduplicate_records,
    split_delivered_orders,
)
from src.data_loader import RawDataError, load_csv_records, validate_raw_directory
from src.data_quality_report import build_quality_report_markdown
from src.data_validation import check_relationship_records, validate_monetary_records
from src.pipeline_config import IST
from src.timestamp_utils import classify_order_time_ist, parse_timestamp_to_ist


class TestTimestampUtils(unittest.TestCase):
    def test_utc_to_ist_conversion(self) -> None:
        parsed_z = parse_timestamp_to_ist("2026-09-27T18:30:00Z")
        self.assertEqual(parsed_z.source_kind, "utc")
        self.assertEqual(parsed_z.ts_ist, datetime(2026, 9, 28, 0, 0, 0, tzinfo=IST))

        parsed_offset = parse_timestamp_to_ist("2026-09-27T20:00:00+00:00")
        self.assertEqual(parsed_offset.ts_ist, datetime(2026, 9, 28, 1, 30, 0, tzinfo=IST))

        parsed_label = parse_timestamp_to_ist("2026-09-27 22:29:59 UTC")
        self.assertEqual(parsed_label.ts_ist, datetime(2026, 9, 28, 3, 59, 59, tzinfo=IST))

    def test_already_ist_not_double_converted(self) -> None:
        parsed_offset = parse_timestamp_to_ist("2026-09-28T01:15:00+05:30")
        self.assertEqual(parsed_offset.source_kind, "ist")
        self.assertEqual(parsed_offset.ts_ist, datetime(2026, 9, 28, 1, 15, 0, tzinfo=IST))

        parsed_label = parse_timestamp_to_ist("2026-09-28 02:45:00 IST")
        self.assertEqual(parsed_label.source_kind, "ist")
        self.assertEqual(parsed_label.ts_ist, datetime(2026, 9, 28, 2, 45, 0, tzinfo=IST))

    def test_naive_timestamp_requires_explicit_timezone(self) -> None:
        unresolved = parse_timestamp_to_ist("2026-09-28 01:00:00")
        self.assertIsNone(unresolved.ts_ist)
        self.assertEqual(unresolved.source_kind, "naive_unresolved")

        explicit_ist = parse_timestamp_to_ist("2026-09-28 01:00:00", naive_assumed_tz="Asia/Kolkata")
        self.assertEqual(explicit_ist.ts_ist, datetime(2026, 9, 28, 1, 0, 0, tzinfo=IST))

    def test_night_window_boundaries(self) -> None:
        # Midnight 00:00:00 IST -> inclusive (True)
        midnight = classify_order_time_ist(datetime(2026, 9, 28, 0, 0, 0, tzinfo=IST))
        self.assertTrue(midnight["is_night_order"])
        self.assertEqual(midnight["order_hour_ist"], 0)

        # 03:59:59 IST -> inclusive (True)
        just_before_four = classify_order_time_ist(datetime(2026, 9, 28, 3, 59, 59, tzinfo=IST))
        self.assertTrue(just_before_four["is_night_order"])

        # Exact 04:00:00 IST -> EXCLUSIVE (False)
        exact_four = classify_order_time_ist(datetime(2026, 9, 28, 4, 0, 0, tzinfo=IST))
        self.assertFalse(exact_four["is_night_order"])
        self.assertEqual(exact_four["order_hour_ist"], 4)

    def test_launch_timestamp_boundaries(self) -> None:
        before = classify_order_time_ist(datetime(2026, 9, 27, 23, 59, 59, tzinfo=IST))
        exact = classify_order_time_ist(datetime(2026, 9, 28, 0, 0, 0, tzinfo=IST))
        after = classify_order_time_ist(datetime(2026, 9, 28, 0, 0, 1, tzinfo=IST))

        self.assertFalse(before["is_since_launch"])
        self.assertTrue(exact["is_since_launch"])
        self.assertTrue(after["is_since_launch"])

    def test_missing_and_invalid_timestamps(self) -> None:
        self.assertEqual(parse_timestamp_to_ist(None).source_kind, "missing")
        self.assertEqual(parse_timestamp_to_ist("   ").source_kind, "missing")
        self.assertEqual(parse_timestamp_to_ist("not-a-date").source_kind, "invalid")

        classified = classify_order_time_ist(None)
        self.assertIsNone(classified["is_night_order"])
        self.assertIsNone(classified["is_since_launch"])


class TestDuplicatesAndIdempotency(unittest.TestCase):
    def test_exact_duplicates_removed_and_conflicts_retained(self) -> None:
        rows = [
            {"order_id": "O1", "amount": "100"},
            {"order_id": "O1", "amount": "100"},  # exact dup
            {"order_id": "O2", "amount": "200"},
            {"order_id": "O2", "amount": "250"},  # conflict
            {"order_id": "O3", "amount": "300"},
        ]
        cleaned, audit, conflicts = deduplicate_records(rows, id_column="order_id")
        self.assertEqual(audit.original_row_count, 5)
        self.assertEqual(audit.exact_duplicate_rows_removed, 1)
        self.assertEqual(audit.conflicting_id_groups, 1)
        self.assertEqual(audit.unresolved_conflict_ids, ["O2"])
        self.assertEqual(len(cleaned), 4)
        self.assertEqual(len(conflicts), 2)
        self.assertTrue(all(r["_has_id_conflict"] for r in conflicts))

    def test_repeated_execution_is_idempotent(self) -> None:
        rows = [
            {"order_id": "O1", "amount": "100"},
            {"order_id": "O1", "amount": "100"},
            {"order_id": "O2", "amount": "200"},
        ]
        pass1, _, _ = deduplicate_records(rows, id_column="order_id")
        pass2, audit2, _ = deduplicate_records(pass1, id_column="order_id")
        self.assertEqual(audit2.exact_duplicate_rows_removed, 0)
        self.assertEqual(pass1, pass2)


class TestCityStandardization(unittest.TestCase):
    def test_explicit_aliases_and_distinct_cities_preserved(self) -> None:
        rows = [
            {"city": "blr"},
            {"city": "  Bengaluru  "},
            {"city": "Mumbai"},
            {"city": "Pune"},
        ]
        alias_map = {"blr": "Bengaluru", "bengaluru": "Bengaluru"}
        cleaned, audit = standardize_cities_records(rows, "city", alias_map)
        self.assertEqual([r["city"] for r in cleaned], ["Bengaluru", "Bengaluru", "Mumbai", "Pune"])
        changed = {a.original_value: a.standardized_value for a in audit if a.was_changed}
        self.assertEqual(changed["blr"], "Bengaluru")
        self.assertEqual(changed["  Bengaluru  "], "Bengaluru")
        self.assertNotIn("Mumbai", changed)
        self.assertNotIn("Pune", changed)


class TestRefundsAndStatuses(unittest.TestCase):
    def test_multiple_refunds_dedup_and_negative_flagging(self) -> None:
        refunds = [
            {"refund_id": "R1", "order_id": "O1", "amount": "50"},
            {"refund_id": "R1", "order_id": "O1", "amount": "50"},  # duplicate refund_id
            {"refund_id": "R2", "order_id": "O1", "amount": "25"},  # legitimate 2nd refund
            {"refund_id": "R3", "order_id": "O2", "amount": "-40"}, # negative refund row
            {"refund_id": "R4", "order_id": "O3", "amount": ""},    # missing amount (not coerced to 0)
        ]
        by_order, stats = aggregate_refunds_by_order(
            refunds,
            order_id_column="order_id",
            amount_column="amount",
            refund_id_column="refund_id",
        )
        self.assertEqual(stats["duplicate_refund_ids_skipped"], 1)
        self.assertEqual(stats["negative_refund_rows"], 1)
        self.assertEqual(stats["missing_amount_rows"], 1)
        self.assertEqual(stats["multi_refund_orders"], 1)
        self.assertEqual(by_order["O1"]["refund_total_raw"], 75.0)
        self.assertEqual(by_order["O1"]["refund_count"], 2)
        self.assertTrue(by_order["O2"]["has_negative_refund"])
        self.assertIsNone(by_order["O3"]["refund_total_raw"])
        self.assertTrue(by_order["O3"]["has_missing_refund_amount"])

    def test_test_orders_and_statuses_split_without_losing_master(self) -> None:
        rows = [
            {"order_id": "O1", "status": "delivered", "is_test": "false"},
            {"order_id": "O2", "status": "delivered", "is_test": "true"},
            {"order_id": "O3", "status": "cancelled", "is_test": "false"},
        ]
        subset, counts = split_delivered_orders(rows, "status", test_flag_column="is_test")
        self.assertEqual(len(rows), 3)  # master untouched
        self.assertEqual(len(subset), 1)
        self.assertEqual(subset[0]["order_id"], "O1")
        self.assertEqual(counts["test_rows_excluded"], 1)
        self.assertEqual(counts["non_delivered_excluded"], 1)


class TestValidationAndLoader(unittest.TestCase):
    def test_missing_financial_values_not_zeroed(self) -> None:
        rows = [{"gmv": "120"}, {"gmv": ""}, {"gmv": "-5"}, {"gmv": "bad"}]
        stats = validate_monetary_records(rows, "gmv")
        self.assertEqual(stats["missing_count"], 1)
        self.assertEqual(stats["invalid_non_numeric_count"], 1)
        self.assertEqual(stats["negative_count"], 1)
        self.assertEqual(stats["zero_count"], 0)

    def test_referential_integrity_detects_orphans_and_duplicates(self) -> None:
        orders = [
            {"order_id": "O1", "customer_id": "C1"},
            {"order_id": "O2", "customer_id": "C_MISSING"},
            {"order_id": "O3", "customer_id": ""},
        ]
        customers = [
            {"customer_id": "C1"},
            {"customer_id": "C1"},  # duplicate PK in dim table
        ]
        res = check_relationship_records(
            "orders -> customers",
            orders,
            customers,
            "customer_id",
            "customer_id",
            "orders",
            "customers",
        )
        self.assertEqual(res.missing_key_rows, 1)
        self.assertEqual(res.unmatched_key_rows, 1)
        self.assertEqual(res.unmatched_unique_keys, 1)
        self.assertTrue(res.right_has_duplicates)

    def test_loader_error_on_missing_or_empty_raw_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty_dir = Path(tmp)
            with self.assertRaises(RawDataError):
                validate_raw_directory(empty_dir)

            empty_csv = empty_dir / "orders.csv"
            empty_csv.write_text("", encoding="utf-8")
            with self.assertRaises(RawDataError):
                load_csv_records(empty_csv, "orders")

            good_csv = empty_dir / "valid.csv"
            good_csv.write_text("order_id,extra\n1,abc\n", encoding="utf-8")
            rows, audit = load_csv_records(good_csv, "valid", expected_columns={"order_id"})
            self.assertEqual(len(rows), 1)
            self.assertEqual(audit.unexpected_columns, ["extra"])

    def test_report_markdown_renders_sections(self) -> None:
        md = build_quality_report_markdown({
            "overall_summary": {"total_raw_rows": 0},
            "issues": [],
            "before_after_counts": [],
            "timestamp_analysis": {},
            "city_standardization": [],
            "order_status_counts": {},
            "financial_validation": {},
            "referential_integrity": [],
        })
        for heading in ("## A.", "## B.", "## C.", "## D.", "## E.", "## F.", "## G."):
            self.assertIn(heading, md)


if __name__ == "__main__":
    unittest.main()
