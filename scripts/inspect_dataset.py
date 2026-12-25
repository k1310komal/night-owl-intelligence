#!/usr/bin/env python3
"""Read-only Phase 1 dataset inspector for Zippto Night Owl.

Uses only the Python 3 standard library so it can run in restricted
environments before external packages are installed.
Never modifies, extracts over, renames, or deletes the source ZIP file.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

DATE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("iso_datetime_tz", re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})$")),
    ("iso_datetime", re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?$")),
    ("iso_date", re.compile(r"^\d{4}-\d{2}-\d{2}$")),
    ("dmy_date", re.compile(r"^\d{2}[-/]\d{2}[-/]\d{4}$")),
]

MISSING_TOKENS = {"", "null", "none", "nan", "na", "n/a", "nil", "-"}
FLOAT_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
INT_RE = re.compile(r"^-?\d+$")


def find_zip_files(search_root: Path) -> list[Path]:
    return sorted(
        p for p in search_root.rglob("*.zip")
        if "node_modules" not in p.parts and ".git" not in p.parts
    )


def classify_extension(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext == ".csv":
        return "CSV"
    if ext == ".json":
        return "JSON"
    if ext in {".md", ".markdown"}:
        return "Markdown"
    if ext == ".txt":
        return "Text"
    if ext in {".parquet", ".feather"}:
        return "Columnar"
    if ext in {".xlsx", ".xls"}:
        return "Excel"
    if ext == ".sql":
        return "SQL"
    return f"Other ({ext or 'no ext'})"


def is_missing(value: str | None) -> bool:
    if value is None:
        return True
    return value.strip().lower() in MISSING_TOKENS


def infer_column_profile(name: str, values: list[str]) -> dict[str, Any]:
    total = len(values)
    missing = 0
    non_missing: list[str] = []
    int_count = 0
    float_count = 0
    bool_count = 0
    date_matches: Counter[str] = Counter()
    numeric_values: list[float] = []
    negative_count = 0

    for raw in values:
        if is_missing(raw):
            missing += 1
            continue
        val = raw.strip()
        non_missing.append(val)
        lower = val.lower()
        if lower in {"true", "false", "0", "1", "yes", "no"}:
            bool_count += 1
        if INT_RE.match(val):
            int_count += 1
            num = float(val)
            numeric_values.append(num)
            if num < 0:
                negative_count += 1
        elif FLOAT_RE.match(val):
            float_count += 1
            num = float(val)
            numeric_values.append(num)
            if num < 0:
                negative_count += 1
        else:
            for label, pattern in DATE_PATTERNS:
                if pattern.match(val):
                    date_matches[label] += 1
                    break

    populated = len(non_missing)
    unique_values = set(non_missing)
    unique_case_folded = {v.lower() for v in non_missing}

    if populated == 0:
        inferred_type = "empty"
    elif int_count == populated:
        inferred_type = "integer"
    elif (int_count + float_count) == populated:
        inferred_type = "float"
    elif sum(date_matches.values()) == populated:
        inferred_type = "datetime/date"
    elif bool_count == populated and len(unique_case_folded) <= 2:
        inferred_type = "boolean"
    else:
        inferred_type = "string"

    profile: dict[str, Any] = {
        "column": name,
        "inferred_type": inferred_type,
        "total_rows": total,
        "missing_count": missing,
        "unique_count": len(unique_values),
        "case_collision_count": len(unique_values) - len(unique_case_folded),
        "sample_values": list(dict.fromkeys(non_missing))[:5],
    }

    if numeric_values:
        profile["min"] = min(numeric_values)
        profile["max"] = max(numeric_values)
        profile["negative_count"] = negative_count

    if date_matches:
        profile["date_formats"] = dict(date_matches)

    if inferred_type == "string" and 0 < len(unique_values) <= 20:
        profile["value_counts"] = dict(Counter(non_missing).most_common(20))

    return profile


def inspect_csv(raw_bytes: bytes) -> dict[str, Any]:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        return {"rows": 0, "columns": 0, "headers": [], "exact_duplicate_rows": 0, "profiles": []}

    headers = rows[0]
    data_rows = rows[1:]
    row_tuples = [tuple(r) for r in data_rows]
    exact_duplicates = len(row_tuples) - len(set(row_tuples))

    padded_rows = [
        r + [""] * (len(headers) - len(r)) if len(r) < len(headers) else r[: len(headers)]
        for r in data_rows
    ]
    length_mismatches = sum(1 for r in data_rows if len(r) != len(headers))

    profiles = []
    id_duplicates: dict[str, int] = {}
    for idx, col in enumerate(headers):
        col_vals = [r[idx] for r in padded_rows]
        prof = infer_column_profile(col, col_vals)
        profiles.append(prof)
        if col.lower() == "id" or col.lower().endswith("_id"):
            non_empty = [v.strip() for v in col_vals if not is_missing(v)]
            dups = len(non_empty) - len(set(non_empty))
            if dups > 0:
                id_duplicates[col] = dups

    return {
        "rows": len(data_rows),
        "columns": len(headers),
        "headers": headers,
        "column_length_mismatches": length_mismatches,
        "exact_duplicate_rows": exact_duplicates,
        "duplicate_id_columns": id_duplicates,
        "profiles": profiles,
    }


def inspect_json(raw_bytes: bytes) -> dict[str, Any]:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    parsed = json.loads(text)
    if isinstance(parsed, list):
        keys: set[str] = set()
        for item in parsed:
            if isinstance(item, dict):
                keys.update(item.keys())
        return {
            "top_level_type": "list",
            "record_count": len(parsed),
            "keys": sorted(keys),
            "sample": parsed[:2],
        }
    if isinstance(parsed, dict):
        return {
            "top_level_type": "object",
            "keys": sorted(parsed.keys()),
            "preview": {k: str(type(v).__name__) for k, v in parsed.items()},
        }
    return {"top_level_type": type(parsed).__name__}


def inspect_zip(zip_path: Path) -> dict[str, Any]:
    report: dict[str, Any] = {
        "zip_path": str(zip_path),
        "zip_size_bytes": zip_path.stat().st_size,
        "entries": [],
        "csv_profiles": {},
        "json_profiles": {},
        "text_documents": {},
    }

    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            file_type = classify_extension(info.filename)
            report["entries"].append({
                "name": info.filename,
                "format": file_type,
                "size_bytes": info.file_size,
                "compressed_bytes": info.compress_size,
            })
            raw = zf.read(info.filename)
            if file_type == "CSV":
                report["csv_profiles"][info.filename] = inspect_csv(raw)
            elif file_type == "JSON":
                try:
                    report["json_profiles"][info.filename] = inspect_json(raw)
                except json.JSONDecodeError as exc:
                    report["json_profiles"][info.filename] = {"error": str(exc)}
            elif file_type in {"Markdown", "Text"}:
                report["text_documents"][info.filename] = raw.decode("utf-8-sig", errors="replace")

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect Zippto Night Owl ZIP dataset (read-only).")
    parser.add_argument("--zip", dest="zip_path", type=Path, help="Explicit path to dataset ZIP file.")
    parser.add_argument("--search-root", type=Path, default=Path("."), help="Root folder to scan for ZIP files.")
    parser.add_argument("--output", type=Path, help="Optional path to write JSON profile output.")
    args = parser.parse_args()

    target_zip = args.zip_path
    if target_zip is None:
        candidates = find_zip_files(args.search_root)
        if not candidates:
            print(
                "STATUS: NO_ZIP_FOUND\n"
                f"No .zip archive was found under '{args.search_root.resolve()}'.\n"
                "Place the original Zippto Night Owl ZIP file in the project directory "
                "(or pass --zip <path>) and re-run this script.",
                file=sys.stderr,
            )
            return 2
        if len(candidates) > 1:
            print("Multiple ZIP files found. Re-run with --zip to select one:", file=sys.stderr)
            for c in candidates:
                print(f"  - {c}", file=sys.stderr)
            return 3
        target_zip = candidates[0]

    if not target_zip.exists() or not target_zip.is_file():
        print(f"ERROR: ZIP file not found: {target_zip}", file=sys.stderr)
        return 1

    report = inspect_zip(target_zip)

    print(f"ZIP: {report['zip_path']} ({report['zip_size_bytes']} bytes)")
    print(f"Files inside ZIP: {len(report['entries'])}")
    for entry in report["entries"]:
        print(f"  - [{entry['format']}] {entry['name']} ({entry['size_bytes']} bytes)")

    for name, prof in report["csv_profiles"].items():
        print(f"\nCSV: {name} | rows={prof['rows']} | cols={prof['columns']} | exact_dups={prof['exact_duplicate_rows']}")
        if prof["duplicate_id_columns"]:
            print(f"  Duplicate ID columns: {prof['duplicate_id_columns']}")
        for col in prof["profiles"]:
            extra = ""
            if "min" in col:
                extra = f" min={col['min']} max={col['max']} neg={col['negative_count']}"
            elif "date_formats" in col:
                extra = f" formats={col['date_formats']}"
            elif col["case_collision_count"] > 0:
                extra = f" case_collisions={col['case_collision_count']}"
            print(
                f"    {col['column']}: type={col['inferred_type']} "
                f"missing={col['missing_count']} unique={col['unique_count']}{extra}"
            )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nProfile written to {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
