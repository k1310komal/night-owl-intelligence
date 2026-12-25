"""Generate structured Phase 2 Data Quality Reports (Markdown + JSON).

Covers sections A–G:
A. Overall summary
B. Issue-wise table
C. Before-and-after dataset row counts
D. Timestamp conversion analysis
E. City standardization audit
F. Order status breakdown
G. Financial & referential validation
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any


def build_quality_report_markdown(payload: dict[str, Any]) -> str:
    """Render a factual Markdown report strictly from measured pipeline outputs."""
    summary = payload.get("overall_summary", {})
    issues = payload.get("issues", [])
    before_after = payload.get("before_after_counts", [])
    ts = payload.get("timestamp_analysis", {})
    cities = payload.get("city_standardization", [])
    statuses = payload.get("order_status_counts", {})
    financials = payload.get("financial_validation", {})
    relationships = payload.get("referential_integrity", [])

    lines = [
        "# DATA_QUALITY_REPORT.md — Zippto Night Owl (Phase 2)",
        "",
        "## A. Overall Summary",
        "",
        f"- Total raw rows: **{summary.get('total_raw_rows', 0)}**",
        f"- Total cleaned rows: **{summary.get('total_cleaned_rows', 0)}**",
        f"- Total rows excluded (exact duplicates): **{summary.get('total_rows_excluded', 0)}**",
        f"- Total duplicate rows removed: **{summary.get('total_duplicate_rows_removed', 0)}**",
        f"- Total test orders identified: **{summary.get('total_test_orders', 0)}**",
        f"- Total invalid records flagged: **{summary.get('total_invalid_records', 0)}**",
        f"- Total unresolved records flagged: **{summary.get('total_unresolved_records', 0)}**",
        "",
        "## B. Issue-Wise Analysis",
        "",
        "| Issue | Dataset | Affected Rows | Action Taken | Remaining Issues |",
        "| --- | --- | ---: | --- | --- |",
    ]
    if issues:
        for row in issues:
            lines.append(
                f"| {row['issue']} | {row['dataset']} | {row['affected_rows']} "
                f"| {row['action_taken']} | {row['remaining_issues']} |"
            )
    else:
        lines.append("| *None recorded* | — | 0 | — | — |")

    lines.extend([
        "",
        "## C. Before-and-After Row Counts",
        "",
        "| Dataset | Raw Rows | Cleaned Rows | Delta |",
        "| --- | ---: | ---: | ---: |",
    ])
    for item in before_after:
        delta = item["cleaned_rows"] - item["raw_rows"]
        lines.append(
            f"| {item['dataset']} | {item['raw_rows']} | {item['cleaned_rows']} | {delta} |"
        )

    lines.extend([
        "",
        "## D. Timestamp Analysis",
        "",
        f"- Raw UTC timestamp rows: **{ts.get('raw_utc_rows', 0)}**",
        f"- Raw IST timestamp rows: **{ts.get('raw_ist_rows', 0)}**",
        f"- Other timezone rows converted to IST: **{ts.get('other_tz_rows', 0)}**",
        f"- Timezone-naive converted rows: **{ts.get('naive_converted_rows', 0)}**",
        f"- Timezone-naive unresolved rows: **{ts.get('naive_unresolved_rows', 0)}**",
        f"- Invalid timestamp rows: **{ts.get('invalid_rows', 0)}**",
        f"- Missing timestamp rows: **{ts.get('missing_rows', 0)}**",
        f"- Successfully converted rows: **{ts.get('successfully_converted_rows', 0)}**",
        f"- Unresolved timestamp rows: **{ts.get('unresolved_rows', 0)}**",
        "",
        "## E. City Standardization",
        "",
        "| Original City | Standardized City | Affected Rows | Changed? |",
        "| --- | --- | ---: | --- |",
    ])
    if cities:
        for c in cities:
            lines.append(
                f"| {c['original_value']} | {c['standardized_value']} | {c['affected_rows']} | {'Yes' if c['was_changed'] else 'No'} |"
            )
    else:
        lines.append("| *No city column processed* | — | 0 | — |")

    lines.extend([
        "",
        "## F. Order Status Analysis",
        "",
        "| Status | Rows |",
        "| --- | ---: |",
    ])
    for status, count in sorted(statuses.items(), key=lambda x: -x[1]):
        lines.append(f"| {status} | {count} |")

    lines.extend([
        "",
        "## G. Financial Validation & Referential Integrity",
        "",
        "| Monetary Field | Missing | Invalid Non-Numeric | Negative |",
        "| --- | ---: | ---: | ---: |",
    ])
    for col, stats in financials.items():
        lines.append(
            f"| {col} | {stats.get('missing_count', 0)} | {stats.get('invalid_non_numeric_count', 0)} | {stats.get('negative_count', 0)} |"
        )

    lines.extend([
        "",
        "| Relationship Check | Join Key | Missing Keys | Unmatched Rows | Right Has Duplicates |",
        "| --- | --- | ---: | ---: | --- |",
    ])
    for rel in relationships:
        lines.append(
            f"| {rel['name']} | {rel['join_key']} | {rel['missing_key_rows']} "
            f"| {rel['unmatched_key_rows']} | {'Yes' if rel['right_has_duplicates'] else 'No'} |"
        )

    return "\n".join(lines) + "\n"


def write_quality_report(payload: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    """Persist JSON and Markdown data quality reports."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "data_quality_report.json"
    md_path = output_dir / "DATA_QUALITY_REPORT.md"

    def _default(obj: Any) -> Any:
        if hasattr(obj, "__dataclass_fields__"):
            return asdict(obj)
        return str(obj)

    json_path.write_text(json.dumps(payload, indent=2, default=_default), encoding="utf-8")
    md_path.write_text(build_quality_report_markdown(payload), encoding="utf-8")
    return json_path, md_path
