"""Timezone-safe timestamp parsing and IST derivation utilities.

Business rules enforced:
- Canonical internal timezone: IST (Asia/Kolkata, UTC+05:30).
- Never label UTC timestamps as IST without conversion.
- Never convert already-IST timestamps a second time.
- Preserve raw timestamp string in an audit field.
- Night order window: [00:00:00, 04:00:00) IST (00:00 inclusive, 04:00 exclusive).
- Night Owl launch: 2026-09-28 00:00:00+05:30 (inclusive).
- Ambiguous timezone-naive timestamps remain unresolved unless an explicit source
  timezone is supplied from verified documentation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from src.pipeline_config import (
    IST,
    NIGHT_END_HOUR_EXCLUSIVE,
    NIGHT_OWL_LAUNCH_IST,
    NIGHT_START_HOUR,
    UTC,
)

IST_SUFFIX_RE = re.compile(r"\s+IST$", re.IGNORECASE)
UTC_SUFFIX_RE = re.compile(r"\s+UTC$", re.IGNORECASE)
ISO_NAIVE_FORMATS = (
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S",
    "%d-%m-%Y %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
)

MISSING_TOKENS = {"", "null", "none", "nan", "na", "n/a"}


@dataclass(frozen=True)
class ParsedTimestamp:
    raw_value: str | None
    ts_ist: datetime | None
    source_kind: str  # 'utc', 'ist', 'other_tz', 'naive_converted', 'naive_unresolved', 'missing', 'invalid'


def parse_timestamp_to_ist(
    raw_value: str | None,
    naive_assumed_tz: str | None = None,
) -> ParsedTimestamp:
    """Parse a single timestamp value into an aware IST datetime without double conversion."""
    if raw_value is None:
        return ParsedTimestamp(raw_value=None, ts_ist=None, source_kind="missing")

    cleaned = str(raw_value).strip()
    if cleaned.lower() in MISSING_TOKENS:
        return ParsedTimestamp(raw_value=raw_value, ts_ist=None, source_kind="missing")

    # Handle trailing literal "IST" label explicitly (already IST — do not shift).
    if IST_SUFFIX_RE.search(cleaned):
        base = IST_SUFFIX_RE.sub("", cleaned).strip()
        dt = _parse_naive(base)
        if dt is None:
            return ParsedTimestamp(raw_value=raw_value, ts_ist=None, source_kind="invalid")
        return ParsedTimestamp(raw_value=raw_value, ts_ist=dt.replace(tzinfo=IST), source_kind="ist")

    # Handle trailing literal "UTC" label explicitly (convert UTC -> IST once).
    if UTC_SUFFIX_RE.search(cleaned):
        base = UTC_SUFFIX_RE.sub("", cleaned).strip()
        dt = _parse_naive(base)
        if dt is None:
            return ParsedTimestamp(raw_value=raw_value, ts_ist=None, source_kind="invalid")
        return ParsedTimestamp(
            raw_value=raw_value,
            ts_ist=dt.replace(tzinfo=UTC).astimezone(IST),
            source_kind="utc",
        )

    # Try ISO 8601 parsing (handles trailing 'Z' and explicit ±HH:MM offsets).
    iso_candidate = cleaned[:-1] + "+00:00" if cleaned.endswith(("Z", "z")) else cleaned
    try:
        dt = datetime.fromisoformat(iso_candidate)
    except ValueError:
        dt = _parse_naive(cleaned)
        if dt is None:
            return ParsedTimestamp(raw_value=raw_value, ts_ist=None, source_kind="invalid")

    if dt.tzinfo is not None:
        offset = dt.utcoffset()
        if offset == timedelta(0):
            return ParsedTimestamp(raw_value=raw_value, ts_ist=dt.astimezone(IST), source_kind="utc")
        if offset == timedelta(hours=5, minutes=30):
            # Already IST offset — preserve wall-clock time without double-converting.
            return ParsedTimestamp(raw_value=raw_value, ts_ist=dt.astimezone(IST), source_kind="ist")
        return ParsedTimestamp(raw_value=raw_value, ts_ist=dt.astimezone(IST), source_kind="other_tz")

    # Timezone-naive timestamp: only convert if caller explicitly supplies verified source tz.
    if naive_assumed_tz is None:
        return ParsedTimestamp(raw_value=raw_value, ts_ist=None, source_kind="naive_unresolved")

    src_tz = ZoneInfo(naive_assumed_tz)
    aware_src = dt.replace(tzinfo=src_tz)
    ts_ist = aware_src.astimezone(IST)
    kind = "ist" if src_tz == IST else ("utc" if src_tz == UTC else "naive_converted")
    return ParsedTimestamp(raw_value=raw_value, ts_ist=ts_ist, source_kind=kind)


def _parse_naive(text: str) -> datetime | None:
    for fmt in ISO_NAIVE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def classify_order_time_ist(ts_ist: datetime | None) -> dict[str, Any]:
    """Derive standardized IST calendar and eligibility flags.

    Night rule: [00:00:00, 04:00:00) IST. An order at exactly 04:00:00 is NOT night.
    Launch rule: ts_ist >= 2026-09-28 00:00:00+05:30.
    """
    if ts_ist is None:
        return {
            "order_ts_ist": None,
            "order_date_ist": None,
            "order_hour_ist": None,
            "order_week": None,
            "is_night_order": None,
            "is_since_launch": None,
        }

    if ts_ist.tzinfo is None:
        raise ValueError("classify_order_time_ist requires a timezone-aware IST datetime.")

    local = ts_ist.astimezone(IST)
    iso_year, iso_week, _ = local.isocalendar()
    hour = local.hour
    # Exactly 04:00:00 has hour == 4 -> False; 00:00:00 has hour == 0 -> True; 03:59:59.999 -> True.
    is_night = NIGHT_START_HOUR <= hour < NIGHT_END_HOUR_EXCLUSIVE
    is_since_launch = local >= NIGHT_OWL_LAUNCH_IST

    return {
        "order_ts_ist": local.isoformat(),
        "order_date_ist": local.date().isoformat(),
        "order_hour_ist": hour,
        "order_week": f"{iso_year}-W{iso_week:02d}",
        "is_night_order": is_night,
        "is_since_launch": is_since_launch,
    }


def add_ist_columns_pandas(
    df: Any,
    raw_col: str,
    naive_assumed_tz: str | None = None,
) -> tuple[Any, dict[str, int]]:
    """Vectorized Pandas conversion preserving original timestamp and reporting counts.

    For ~300,000 rows, converts distinct raw timestamp strings via memoization before
    mapping back to the Series — avoiding slow per-row datetime parsing overhead.
    """
    import pandas as pd

    out = df.copy()
    audit_col = f"{raw_col}_raw_audit"
    out[audit_col] = out[raw_col]

    unique_vals = out[raw_col].dropna().astype(str).unique()
    ts_map: dict[str, str | None] = {}
    kind_map: dict[str, str] = {}
    for val in unique_vals:
        parsed = parse_timestamp_to_ist(val, naive_assumed_tz=naive_assumed_tz)
        ts_map[val] = parsed.ts_ist.isoformat() if parsed.ts_ist else None
        kind_map[val] = parsed.source_kind

    raw_str = out[raw_col].astype("string")
    source_kind = raw_str.map(kind_map).fillna("missing")
    parsed_iso = raw_str.map(ts_map)
    ts_ist = pd.to_datetime(parsed_iso, utc=True, errors="coerce").dt.tz_convert("Asia/Kolkata")

    out["order_ts_ist"] = ts_ist
    out["timestamp_source_kind"] = source_kind
    out["order_date_ist"] = ts_ist.dt.strftime("%Y-%m-%d")
    out["order_hour_ist"] = ts_ist.dt.hour.astype("Int64")
    iso_cal = ts_ist.dt.isocalendar()
    out["order_week"] = (
        iso_cal["year"].astype("string") + "-W" + iso_cal["week"].astype("Int64").astype("string").str.zfill(2)
    ).where(ts_ist.notna(), pd.NA)
    out["is_night_order"] = (
        (ts_ist.dt.hour >= NIGHT_START_HOUR) & (ts_ist.dt.hour < NIGHT_END_HOUR_EXCLUSIVE)
    ).where(ts_ist.notna(), pd.NA).astype("boolean")
    launch_ts = pd.Timestamp(NIGHT_OWL_LAUNCH_IST.astimezone(timezone.utc)).tz_convert("Asia/Kolkata")
    out["is_since_launch"] = (ts_ist >= launch_ts).where(ts_ist.notna(), pd.NA).astype("boolean")

    counts_raw = source_kind.value_counts(dropna=False).to_dict()
    summary = {
        "raw_utc_rows": int(counts_raw.get("utc", 0)),
        "raw_ist_rows": int(counts_raw.get("ist", 0)),
        "other_tz_rows": int(counts_raw.get("other_tz", 0)),
        "naive_converted_rows": int(counts_raw.get("naive_converted", 0)),
        "naive_unresolved_rows": int(counts_raw.get("naive_unresolved", 0)),
        "missing_rows": int(counts_raw.get("missing", 0)),
        "invalid_rows": int(counts_raw.get("invalid", 0)),
        "successfully_converted_rows": int(ts_ist.notna().sum()),
        "unresolved_rows": int(ts_ist.isna().sum()),
    }
    return out, summary
