"""Auditable, dataset-driven city standardization utilities.

Never merges genuinely different cities and never invents city aliases without
an explicit mapping built from inspecting the actual dataset.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CityStandardizationEntry:
    original_value: str
    standardized_value: str
    affected_rows: int
    was_changed: bool


def normalize_city_value(raw_city: str | None, alias_map: dict[str, str]) -> str | None:
    """Normalize whitespace/casing and apply only explicitly approved aliases."""
    if raw_city is None:
        return None
    collapsed = " ".join(str(raw_city).strip().split())
    if not collapsed or collapsed.lower() in {"null", "none", "nan", "na", "n/a"}:
        return None

    lookup_key = collapsed.lower()
    normalized_aliases = {" ".join(k.strip().split()).lower(): v.strip() for k, v in alias_map.items()}
    if lookup_key in normalized_aliases:
        return normalized_aliases[lookup_key]

    # Title-case only as a cosmetic default without merging distinct names.
    return collapsed.title()


def standardize_cities_records(
    rows: list[dict[str, Any]],
    city_column: str,
    alias_map: dict[str, str],
) -> tuple[list[dict[str, Any]], list[CityStandardizationEntry]]:
    """Apply city standardization to record dicts and return an exact audit table."""
    counts: Counter[tuple[str, str]] = Counter()
    cleaned_rows: list[dict[str, Any]] = []

    for row in rows:
        original = row.get(city_column)
        standardized = normalize_city_value(original, alias_map)
        updated = dict(row)
        updated[f"{city_column}_raw"] = original
        updated[city_column] = standardized
        cleaned_rows.append(updated)
        if original is not None:
            orig_str = str(original)
            std_str = standardized if standardized is not None else "<MISSING>"
            counts[(orig_str, std_str)] += 1

    audit = [
        CityStandardizationEntry(
            original_value=orig,
            standardized_value=std,
            affected_rows=cnt,
            was_changed=(orig != std),
        )
        for (orig, std), cnt in sorted(counts.items(), key=lambda item: (-item[1], item[0][0]))
    ]
    return cleaned_rows, audit


def standardize_cities_pandas(
    df: Any,
    city_column: str,
    alias_map: dict[str, str],
) -> tuple[Any, list[CityStandardizationEntry]]:
    """Vectorized Pandas city standardization with exact original→standardized counts."""
    import pandas as pd

    out = df.copy()
    out[f"{city_column}_raw"] = out[city_column]

    unique_cities = out[city_column].dropna().astype(str).unique()
    mapping = {val: normalize_city_value(val, alias_map) for val in unique_cities}
    out[city_column] = out[city_column].astype("string").map(mapping)

    audit_df = (
        pd.DataFrame({
            "orig": out[f"{city_column}_raw"].astype("string"),
            "std": out[city_column].astype("string").fillna("<MISSING>"),
        })
        .dropna(subset=["orig"])
        .groupby(["orig", "std"], dropna=False)
        .size()
        .reset_index(name="cnt")
        .sort_values(["cnt", "orig"], ascending=[False, True])
    )
    audit = [
        CityStandardizationEntry(
            original_value=str(r.orig),
            standardized_value=str(r.std),
            affected_rows=int(r.cnt),
            was_changed=(str(r.orig) != str(r.std)),
        )
        for r in audit_df.itertuples(index=False)
    ]
    return out, audit
