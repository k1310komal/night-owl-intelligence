#!/usr/bin/env python3
"""Main execution entrypoint for Phase 2 — Data Cleaning & Data Quality Validation.

Refuses to run on fabricated data or unverified schemas.
Checks:
1. data/raw/ exists and contains unmodified source files.
2. Verified schema config JSON (--config) is supplied from actual Phase 1 inspection.
3. Pandas & NumPy are available for vectorized ~300,000-row execution.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import sys
from pathlib import Path

from src.data_cleaning import clean_orders_pandas
from src.data_loader import RawDataError, load_dataset_pandas, validate_raw_directory
from src.data_quality_report import write_quality_report
from src.data_validation import check_relationship_pandas
from src.pipeline_config import DEFAULT_PROCESSED_DIR, DEFAULT_RAW_DIR, DEFAULT_REPORT_DIR, DatasetSpec

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
logger = logging.getLogger("phase2_pipeline")


def check_runtime_dependencies() -> list[str]:
    missing = [pkg for pkg in ("pandas", "numpy") if importlib.util.find_spec(pkg) is None]
    return missing


def run_pipeline(raw_dir: Path, processed_dir: Path, report_dir: Path, config_path: Path | None) -> int:
    # Step 1: Verify raw files exist (never modify raw data).
    try:
        raw_files = validate_raw_directory(raw_dir)
    except RawDataError as exc:
        logger.error("STATUS: BLOCKED_NO_RAW_DATA — %s", exc)
        return 2

    logger.info("Found %d source files in %s (read-only).", len(raw_files), raw_dir)

    # Step 2: Require verified Phase 1 schema mapping so zero column names are guessed.
    if config_path is None or not config_path.exists():
        logger.error(
            "STATUS: BLOCKED_MISSING_SCHEMA_CONFIG — Provide --config <verified_schema.json> "
            "generated from actual Phase 1 dataset inspection before running Phase 2."
        )
        return 3

    # Step 3: Verify vectorized analytics runtime.
    missing_pkgs = check_runtime_dependencies()
    if missing_pkgs:
        logger.error(
            "STATUS: BLOCKED_MISSING_PACKAGES — Install required packages first: %s",
            ", ".join(missing_pkgs),
        )
        return 4

    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    orders_spec = DatasetSpec(**cfg["orders"])
    orders_df, orders_audit = load_dataset_pandas(raw_dir, orders_spec)
    if orders_df is None or orders_audit is None:
        logger.error("Orders dataset failed to load.")
        return 5

    result = clean_orders_pandas(
        df=orders_df,
        order_id_col=orders_spec.primary_key or "order_id",
        timestamp_col=orders_spec.timestamp_columns[0],
        status_col=cfg["order_status_column"],
        city_col=orders_spec.city_column,
        city_alias_map=cfg.get("city_alias_map", {}),
        test_flag_col=cfg.get("test_order_flag_column"),
        delivered_values=tuple(cfg.get("status_delivered_values", ("delivered",))),
        monetary_cols=orders_spec.monetary_columns,
        naive_assumed_tz=cfg.get("naive_timestamp_assumed_tz"),
    )

    processed_dir.mkdir(parents=True, exist_ok=True)
    result["cleaned_master"].to_csv(processed_dir / "cleaned_orders.csv", index=False)
    result["delivered_analysis_ready"].to_csv(
        processed_dir / "cleaned_delivered_orders.csv", index=False
    )

    rel_results = []
    before_after = [
        {
            "dataset": "orders",
            "raw_rows": orders_audit.row_count,
            "cleaned_rows": int(len(result["cleaned_master"])),
        },
        {
            "dataset": "orders_delivered_analysis_ready",
            "raw_rows": orders_audit.row_count,
            "cleaned_rows": int(len(result["delivered_analysis_ready"])),
        },
    ]

    for extra_cfg in cfg.get("supporting_datasets", []):
        spec = DatasetSpec(**extra_cfg["spec"])
        df_sup, audit_sup = load_dataset_pandas(raw_dir, spec)
        if df_sup is None or audit_sup is None:
            continue
        cleaned_sup = df_sup.drop_duplicates(keep="first").copy()
        cleaned_sup.to_csv(processed_dir / f"cleaned_{spec.logical_name}.csv", index=False)
        before_after.append({
            "dataset": spec.logical_name,
            "raw_rows": audit_sup.row_count,
            "cleaned_rows": int(len(cleaned_sup)),
        })
        if extra_cfg.get("orders_fk_column") and spec.primary_key:
            rel = check_relationship_pandas(
                name=f"orders -> {spec.logical_name}",
                left_df=result["cleaned_master"],
                right_df=cleaned_sup,
                left_key=extra_cfg["orders_fk_column"],
                right_key=spec.primary_key,
                left_dataset="orders",
                right_dataset=spec.logical_name,
            )
            rel_results.append(rel)

    dup = result["duplicate_audit"]
    ts = result["timestamp_summary"]
    payload = {
        "overall_summary": {
            "total_raw_rows": orders_audit.row_count,
            "total_cleaned_rows": int(len(result["cleaned_master"])),
            "total_rows_excluded": dup.exact_duplicate_rows_removed,
            "total_duplicate_rows_removed": dup.exact_duplicate_rows_removed,
            "total_test_orders": result["test_order_count"],
            "total_invalid_records": ts["invalid_rows"],
            "total_unresolved_records": dup.conflicting_id_groups + ts["unresolved_rows"],
        },
        "issues": [
            {
                "issue": "Exact duplicate rows",
                "dataset": "orders",
                "affected_rows": dup.exact_duplicate_rows_removed,
                "action_taken": "Removed keeping first occurrence",
                "remaining_issues": "0",
            },
            {
                "issue": "Conflicting duplicate order IDs",
                "dataset": "orders",
                "affected_rows": dup.conflicting_id_groups,
                "action_taken": "Retained and flagged (_has_id_conflict=True)",
                "remaining_issues": f"{dup.conflicting_id_groups} groups need review",
            },
        ],
        "before_after_counts": before_after,
        "timestamp_analysis": ts,
        "city_standardization": [c.__dict__ for c in result["city_audit"]],
        "order_status_counts": result["status_counts"],
        "financial_validation": result["financial_flags"],
        "referential_integrity": [r.__dict__ for r in rel_results],
    }
    json_path, md_path = write_quality_report(payload, report_dir)
    logger.info("Phase 2 complete. Reports written to %s and %s", json_path, md_path)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Zippto Night Owl Phase 2 cleaning pipeline.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--processed-dir", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--config", type=Path, default=None, help="Path to verified Phase 1 schema JSON.")
    args = parser.parse_args()
    return run_pipeline(args.raw_dir, args.processed_dir, args.report_dir, args.config)


if __name__ == "__main__":
    raise SystemExit(main())
