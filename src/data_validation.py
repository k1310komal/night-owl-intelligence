"""Referential-integrity and monetary/cost validation checks for Phase 2.

Never silently removes unmatched rows; reports exact orphan counts and financial anomalies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RelationshipCheckResult:
    name: str
    left_dataset: str
    right_dataset: str
    join_key: str
    left_total_rows: int
    missing_key_rows: int
    unmatched_key_rows: int
    unmatched_unique_keys: int
    right_has_duplicates: bool


def check_relationship_records(
    name: str,
    left_rows: list[dict[str, Any]],
    right_rows: list[dict[str, Any]],
    left_key: str,
    right_key: str,
    left_dataset: str,
    right_dataset: str,
) -> RelationshipCheckResult:
    """Validate foreign-key coverage and detect many-to-many risks on record lists."""
    right_keys_list = [
        str(r.get(right_key)).strip()
        for r in right_rows
        if r.get(right_key) is not None and str(r.get(right_key)).strip() != ""
    ]
    right_keys_set = set(right_keys_list)
    right_has_duplicates = len(right_keys_list) != len(right_keys_set)

    missing_key_rows = 0
    unmatched_rows = 0
    unmatched_keys: set[str] = set()
    for row in left_rows:
        raw_val = row.get(left_key)
        if raw_val is None or str(raw_val).strip() == "":
            missing_key_rows += 1
            continue
        key = str(raw_val).strip()
        if key not in right_keys_set:
            unmatched_rows += 1
            unmatched_keys.add(key)

    return RelationshipCheckResult(
        name=name,
        left_dataset=left_dataset,
        right_dataset=right_dataset,
        join_key=f"{left_key} -> {right_key}",
        left_total_rows=len(left_rows),
        missing_key_rows=missing_key_rows,
        unmatched_key_rows=unmatched_rows,
        unmatched_unique_keys=len(unmatched_keys),
        right_has_duplicates=right_has_duplicates,
    )


def validate_monetary_records(
    rows: list[dict[str, Any]],
    column: str,
    allow_negative: bool = False,
) -> dict[str, int]:
    """Validate numeric monetary values without replacing missing entries with zero."""
    stats = {
        "total_rows": len(rows),
        "missing_count": 0,
        "invalid_non_numeric_count": 0,
        "negative_count": 0,
        "zero_count": 0,
    }
    for row in rows:
        raw = row.get(column)
        if raw is None or str(raw).strip().lower() in {"", "null", "none", "nan", "na"}:
            stats["missing_count"] += 1
            continue
        try:
            val = float(str(raw).strip())
        except ValueError:
            stats["invalid_non_numeric_count"] += 1
            continue
        if val == 0:
            stats["zero_count"] += 1
        elif val < 0 and not allow_negative:
            stats["negative_count"] += 1
    return stats


def check_relationship_pandas(
    name: str,
    left_df: Any,
    right_df: Any,
    left_key: str,
    right_key: str,
    left_dataset: str,
    right_dataset: str,
) -> RelationshipCheckResult:
    """Vectorized Pandas referential-integrity validation for large tables."""
    left_keys = left_df[left_key].astype("string").str.strip()
    right_keys = right_df[right_key].astype("string").str.strip().dropna()

    right_set = set(right_keys.unique().tolist())
    right_has_dups = bool(right_keys.duplicated().any())
    missing_mask = left_keys.isna() | (left_keys == "")
    present_keys = left_keys[~missing_mask]
    unmatched_mask = ~present_keys.isin(right_set)

    return RelationshipCheckResult(
        name=name,
        left_dataset=left_dataset,
        right_dataset=right_dataset,
        join_key=f"{left_key} -> {right_key}",
        left_total_rows=int(len(left_df)),
        missing_key_rows=int(missing_mask.sum()),
        unmatched_key_rows=int(unmatched_mask.sum()),
        unmatched_unique_keys=int(present_keys[unmatched_mask].nunique()),
        right_has_duplicates=right_has_dups,
    )
