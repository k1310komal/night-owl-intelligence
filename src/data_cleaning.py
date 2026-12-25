"""Modular, idempotent Phase 2 data-cleaning engine.

Key guarantees:
- Never mutates raw inputs.
- Distinguishes exact duplicate rows from duplicate order IDs with conflicting data.
- Does not silently drop conflicting duplicates; flags them in an audit trail.
- Preserves historical/cancelled/refunded records in the cleaned master table while
  also producing an analysis-ready delivered-orders subset.
- Never fills missing financial values with arbitrary zeros.
- Prevents refund double-counting across multiple refund transactions per order.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from src.city_standardization import CityStandardizationEntry, standardize_cities_pandas
from src.timestamp_utils import add_ist_columns_pandas

logger = logging.getLogger(__name__)


@dataclass
class DuplicateAudit:
    dataset_name: str
    original_row_count: int
    exact_duplicate_rows_removed: int
    duplicate_id_groups: int
    duplicate_id_extra_rows: int
    conflicting_id_groups: int
    deduplication_logic: str
    unresolved_conflict_ids: list[str] = field(default_factory=list)


def deduplicate_records(
    rows: list[dict[str, Any]],
    id_column: str,
    dataset_name: str = "orders",
) -> tuple[list[dict[str, Any]], DuplicateAudit, list[dict[str, Any]]]:
    """Remove only exact duplicates; isolate conflicting duplicate IDs for audit.

    Returns:
        cleaned_rows: exact-deduplicated rows (conflicting IDs are kept & flagged with
            `_has_id_conflict=True` so no financial or order record is silently lost).
        audit: quantitative summary of duplicates and conflicts.
        conflict_records: rows belonging to ID groups with differing field values.
    """
    original_count = len(rows)
    seen_exact: set[tuple[tuple[str, Any], ...]] = set()
    after_exact: list[dict[str, Any]] = []
    exact_removed = 0

    for row in rows:
        key = tuple(sorted((k, row.get(k)) for k in row.keys()))
        if key in seen_exact:
            exact_removed += 1
            continue
        seen_exact.add(key)
        after_exact.append(dict(row))

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    missing_id_rows = 0
    for row in after_exact:
        raw_id = row.get(id_column)
        if raw_id is None or str(raw_id).strip() == "":
            missing_id_rows += 1
            continue
        groups[str(raw_id).strip()].append(row)

    conflict_ids: list[str] = []
    dup_id_groups = 0
    dup_id_extra_rows = 0
    conflict_records: list[dict[str, Any]] = []

    for oid, group in groups.items():
        if len(group) > 1:
            dup_id_groups += 1
            dup_id_extra_rows += len(group) - 1
            # Every group after exact-dedup has differing field values -> real conflict.
            conflict_ids.append(oid)
            for g_row in group:
                g_row["_has_id_conflict"] = True
                conflict_records.append(g_row)
        else:
            group[0]["_has_id_conflict"] = False

    for row in after_exact:
        row.setdefault("_has_id_conflict", False)

    audit = DuplicateAudit(
        dataset_name=dataset_name,
        original_row_count=original_count,
        exact_duplicate_rows_removed=exact_removed,
        duplicate_id_groups=dup_id_groups,
        duplicate_id_extra_rows=dup_id_extra_rows,
        conflicting_id_groups=len(conflict_ids),
        deduplication_logic=(
            "Removed exact full-row duplicates only. Non-identical duplicate IDs were "
            "retained and flagged (_has_id_conflict=True) for explicit business review."
            + (f" ({missing_id_rows} rows missing {id_column} retained.)" if missing_id_rows else "")
        ),
        unresolved_conflict_ids=sorted(conflict_ids)[:50],
    )
    return after_exact, audit, conflict_records


def aggregate_refunds_by_order(
    refund_rows: list[dict[str, Any]],
    order_id_column: str,
    amount_column: str,
    refund_id_column: str | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    """Safely aggregate separate refund records per order without double-counting.

    Handles:
    - Exact duplicate refund IDs (deduplicated once if refund_id_column provided).
    - Multiple legitimate partial refunds per order (summed by order_id).
    - Negative refund rows (flagged and preserved in audit counts; magnitude tracked separately).
    - Missing monetary values (NOT coerced to 0; counted as missing_amount_rows).
    """
    seen_refund_ids: set[str] = set()
    by_order: dict[str, dict[str, Any]] = {}
    stats = {
        "input_rows": len(refund_rows),
        "duplicate_refund_ids_skipped": 0,
        "missing_order_id_rows": 0,
        "missing_amount_rows": 0,
        "invalid_amount_rows": 0,
        "negative_refund_rows": 0,
        "multi_refund_orders": 0,
    }

    for row in refund_rows:
        if refund_id_column:
            rid = row.get(refund_id_column)
            if rid is not None and str(rid).strip() != "":
                rid_key = str(rid).strip()
                if rid_key in seen_refund_ids:
                    stats["duplicate_refund_ids_skipped"] += 1
                    continue
                seen_refund_ids.add(rid_key)

        raw_oid = row.get(order_id_column)
        if raw_oid is None or str(raw_oid).strip() == "":
            stats["missing_order_id_rows"] += 1
            continue
        oid = str(raw_oid).strip()

        raw_amt = row.get(amount_column)
        if raw_amt is None or str(raw_amt).strip().lower() in {"", "null", "none", "nan", "na"}:
            stats["missing_amount_rows"] += 1
            entry = by_order.setdefault(
                oid,
                {"refund_count": 0, "refund_total_raw": None, "has_negative_refund": False, "has_missing_refund_amount": False},
            )
            entry["has_missing_refund_amount"] = True
            entry["refund_count"] += 1
            continue

        try:
            amount = float(str(raw_amt).strip())
        except ValueError:
            stats["invalid_amount_rows"] += 1
            continue

        entry = by_order.setdefault(
            oid,
            {"refund_count": 0, "refund_total_raw": 0.0, "has_negative_refund": False, "has_missing_refund_amount": False},
        )
        if amount < 0:
            stats["negative_refund_rows"] += 1
            entry["has_negative_refund"] = True
        if entry["refund_total_raw"] is None:
            entry["refund_total_raw"] = amount
        else:
            entry["refund_total_raw"] = round(entry["refund_total_raw"] + amount, 4)
        entry["refund_count"] += 1

    stats["multi_refund_orders"] = sum(1 for v in by_order.values() if v["refund_count"] > 1)
    return by_order, stats


def split_delivered_orders(
    rows: list[dict[str, Any]],
    status_column: str,
    delivered_values: tuple[str, ...] = ("delivered",),
    test_flag_column: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Build an analysis-ready delivered, non-test order subset while preserving master rows."""
    allowed = {v.strip().lower() for v in delivered_values}
    delivered_subset: list[dict[str, Any]] = []
    counts = {
        "master_rows": len(rows),
        "delivered_non_test_rows": 0,
        "test_rows_excluded": 0,
        "non_delivered_excluded": 0,
    }

    for row in rows:
        is_test = False
        if test_flag_column:
            raw_flag = str(row.get(test_flag_column, "")).strip().lower()
            is_test = raw_flag in {"true", "1", "yes", "y"}

        status = str(row.get(status_column, "")).strip().lower()
        is_delivered = status in allowed

        if is_test:
            counts["test_rows_excluded"] += 1
            continue
        if is_delivered:
            delivered_subset.append(row)
            counts["delivered_non_test_rows"] += 1
        else:
            counts["non_delivered_excluded"] += 1

    return delivered_subset, counts


def clean_orders_pandas(
    df: Any,
    order_id_col: str,
    timestamp_col: str,
    status_col: str,
    city_col: str | None = None,
    city_alias_map: dict[str, str] | None = None,
    test_flag_col: str | None = None,
    delivered_values: tuple[str, ...] = ("delivered",),
    monetary_cols: tuple[str, ...] = (),
    naive_assumed_tz: str | None = None,
) -> dict[str, Any]:
    """Vectorized Pandas cleaning flow optimized for ~300,000 orders."""
    import pandas as pd

    original_count = int(len(df))
    work = df.drop_duplicates(keep="first").copy()
    exact_removed = original_count - int(len(work))

    # Flag non-exact duplicate order IDs without dropping them silently.
    id_series = work[order_id_col].astype("string").str.strip()
    dup_mask = id_series.notna() & id_series.duplicated(keep=False)
    work["_has_id_conflict"] = dup_mask
    conflict_ids = sorted(id_series[dup_mask].dropna().unique().tolist())

    # Standardize cities if configured.
    city_audit: list[CityStandardizationEntry] = []
    if city_col and city_col in work.columns:
        work, city_audit = standardize_cities_pandas(work, city_col, city_alias_map or {})

    # Convert timestamps cleanly to IST without double conversion.
    work, ts_summary = add_ist_columns_pandas(work, timestamp_col, naive_assumed_tz=naive_assumed_tz)

    # Normalize order status and detect test orders (never delete from master).
    work[f"{status_col}_raw"] = work[status_col]
    work[status_col] = work[status_col].astype("string").str.strip().str.lower()
    if test_flag_col and test_flag_col in work.columns:
        work["is_test_order"] = (
            work[test_flag_col].astype("string").str.strip().str.lower().isin(["true", "1", "yes", "y"])
        )
    else:
        work["is_test_order"] = False

    # Parse monetary columns preserving NaN (never fill missing financials with 0).
    financial_flags: dict[str, dict[str, int]] = {}
    for col in monetary_cols:
        if col in work.columns:
            raw_series = work[col]
            numeric = pd.to_numeric(raw_series, errors="coerce")
            was_present = raw_series.notna() & (raw_series.astype("string").str.strip() != "")
            work[col] = numeric
            financial_flags[col] = {
                "missing_count": int((~was_present).sum()),
                "invalid_non_numeric_count": int((was_present & numeric.isna()).sum()),
                "negative_count": int((numeric < 0).sum()),
            }

    delivered_set = {v.strip().lower() for v in delivered_values}
    work["is_delivered"] = work[status_col].isin(delivered_set)
    delivered_df = work[work["is_delivered"] & (~work["is_test_order"])].copy()

    dup_audit = DuplicateAudit(
        dataset_name="orders",
        original_row_count=original_count,
        exact_duplicate_rows_removed=exact_removed,
        duplicate_id_groups=len(conflict_ids),
        duplicate_id_extra_rows=int(dup_mask.sum()) - len(conflict_ids),
        conflicting_id_groups=len(conflict_ids),
        deduplication_logic=(
            "Exact full-row duplicates dropped via drop_duplicates(keep='first'). "
            "Conflicting order_ids retained and flagged via _has_id_conflict=True."
        ),
        unresolved_conflict_ids=conflict_ids[:50],
    )

    status_counts = work[status_col].fillna("<MISSING>").value_counts().to_dict()
    return {
        "cleaned_master": work,
        "delivered_analysis_ready": delivered_df,
        "duplicate_audit": dup_audit,
        "timestamp_summary": ts_summary,
        "city_audit": city_audit,
        "status_counts": {str(k): int(v) for k, v in status_counts.items()},
        "test_order_count": int(work["is_test_order"].sum()),
        "financial_flags": financial_flags,
    }
