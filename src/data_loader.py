"""Read-only data loader for Zippto Night Owl Phase 2.

Reads exclusively from data/raw/ (never modifies, renames, or overwrites source files).
Validates file existence, non-empty size, readability, and unexpected columns.
Uses vectorized Pandas/NumPy dtypes when installed; provides clear errors otherwise.
"""

from __future__ import annotations

import csv
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.pipeline_config import DatasetSpec

logger = logging.getLogger(__name__)


class RawDataError(FileNotFoundError):
    """Raised when required raw datasets are missing, empty, or unreadable."""


@dataclass
class LoadAudit:
    logical_name: str
    path: str
    row_count: int
    columns: list[str]
    unexpected_columns: list[str] = field(default_factory=list)
    missing_expected_columns: list[str] = field(default_factory=list)
    file_size_bytes: int = 0


def validate_raw_directory(raw_dir: Path) -> list[Path]:
    """Ensure data/raw/ exists and contains at least one readable source file."""
    if not raw_dir.exists():
        raise RawDataError(
            f"Raw data directory not found: '{raw_dir.resolve()}'. "
            "Place the unmodified original dataset files under data/raw/ before running Phase 2."
        )
    if not raw_dir.is_dir():
        raise RawDataError(f"Expected '{raw_dir.resolve()}' to be a directory.")

    files = sorted(
        p for p in raw_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".csv", ".json", ".parquet", ".zip"}
    )
    if not files:
        raise RawDataError(
            f"No source files (.csv, .json, .parquet, .zip) found in '{raw_dir.resolve()}'. "
            "Phase 2 cannot execute on fabricated data."
        )
    return files


def _check_file_integrity(path: Path, logical_name: str, required: bool) -> bool:
    if not path.exists():
        if required:
            raise RawDataError(
                f"Required dataset '{logical_name}' missing at '{path.resolve()}'."
            )
        logger.warning("Optional dataset '%s' not found at %s; skipping.", logical_name, path)
        return False
    if path.stat().st_size == 0:
        raise RawDataError(
            f"Dataset '{logical_name}' at '{path.resolve()}' is empty (0 bytes)."
        )
    return True


def _compare_columns(
    actual_cols: list[str],
    expected_cols: set[str],
) -> tuple[list[str], list[str]]:
    if not expected_cols:
        return [], []
    actual_set = set(actual_cols)
    unexpected = sorted(actual_set - expected_cols)
    missing = sorted(expected_cols - actual_set)
    return unexpected, missing


def load_csv_records(
    path: Path,
    logical_name: str,
    expected_columns: set[str] | None = None,
) -> tuple[list[dict[str, str]], LoadAudit]:
    """Load a CSV into memory as string dictionaries (stdlib-safe read-only loader)."""
    if not path.exists():
        raise RawDataError(f"Dataset '{logical_name}' missing at '{path.resolve()}'.")
    size = path.stat().st_size
    if size == 0:
        raise RawDataError(f"Dataset '{logical_name}' at '{path.resolve()}' is empty (0 bytes).")

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise RawDataError(
                    f"Dataset '{logical_name}' at '{path.resolve()}' has no header row."
                )
            columns = [col.strip() for col in reader.fieldnames]
            rows = list(reader)
    except UnicodeDecodeError as exc:
        raise RawDataError(
            f"Dataset '{logical_name}' at '{path.resolve()}' is not valid UTF-8: {exc}"
        ) from exc
    except csv.Error as exc:
        raise RawDataError(
            f"Dataset '{logical_name}' at '{path.resolve()}' is corrupted CSV: {exc}"
        ) from exc

    unexpected, missing = _compare_columns(columns, expected_columns or set())
    if unexpected:
        logger.warning("Dataset '%s' has unexpected columns: %s", logical_name, unexpected)
    if missing:
        logger.warning("Dataset '%s' missing expected columns: %s", logical_name, missing)

    audit = LoadAudit(
        logical_name=logical_name,
        path=str(path),
        row_count=len(rows),
        columns=columns,
        unexpected_columns=unexpected,
        missing_expected_columns=missing,
        file_size_bytes=size,
    )
    return rows, audit


def load_json_records(path: Path, logical_name: str) -> tuple[Any, LoadAudit]:
    """Load a JSON file (supporting documents, cost tables, or rules) safely."""
    if not path.exists():
        raise RawDataError(f"JSON file '{logical_name}' missing at '{path.resolve()}'.")
    size = path.stat().st_size
    if size == 0:
        raise RawDataError(f"JSON file '{logical_name}' at '{path.resolve()}' is empty.")

    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise RawDataError(
            f"JSON file '{logical_name}' at '{path.resolve()}' is malformed JSON: {exc}"
        ) from exc

    if isinstance(payload, list):
        cols = sorted({k for item in payload if isinstance(item, dict) for k in item.keys()})
        count = len(payload)
    elif isinstance(payload, dict):
        cols = sorted(payload.keys())
        count = 1
    else:
        cols = []
        count = 1

    audit = LoadAudit(
        logical_name=logical_name,
        path=str(path),
        row_count=count,
        columns=cols,
        file_size_bytes=size,
    )
    return payload, audit


def load_dataset_pandas(
    raw_dir: Path,
    spec: DatasetSpec,
    dtype_overrides: dict[str, Any] | None = None,
) -> tuple[Any | None, LoadAudit | None]:
    """High-performance Pandas loader for ~300,000-row production runs.

    Keeps raw IDs as strings unless overridden so leading zeros and ID collisions
    are preserved cleanly for validation.
    """
    import pandas as pd  # Lazy import so stdlib tests work without Pandas installed

    path = raw_dir / spec.filename
    if not _check_file_integrity(path, spec.logical_name, spec.required):
        return None, None

    suffix = path.suffix.lower()
    if suffix == ".csv":
        try:
            df = pd.read_csv(
                path,
                dtype=dtype_overrides or "string",
                keep_default_na=True,
                low_memory=False,
            )
        except Exception as exc:
            raise RawDataError(
                f"Failed to read CSV '{spec.logical_name}' at '{path.resolve()}': {exc}"
            ) from exc
    elif suffix == ".json":
        try:
            df = pd.read_json(path)
        except ValueError as exc:
            raise RawDataError(
                f"Failed to read JSON '{spec.logical_name}' at '{path.resolve()}': {exc}"
            ) from exc
    elif suffix == ".parquet":
        df = pd.read_parquet(path)
    else:
        raise RawDataError(f"Unsupported format '{suffix}' for '{spec.logical_name}'.")

    expected = {
        c for c in (
            spec.primary_key,
            spec.city_column,
            *spec.timestamp_columns,
            *spec.monetary_columns,
        )
        if c is not None
    }
    unexpected, missing = _compare_columns(list(df.columns), expected)
    if unexpected:
        logger.warning("Dataset '%s' has unexpected columns: %s", spec.logical_name, unexpected)
    if missing:
        logger.warning("Dataset '%s' missing configured columns: %s", spec.logical_name, missing)

    audit = LoadAudit(
        logical_name=spec.logical_name,
        path=str(path),
        row_count=int(len(df)),
        columns=[str(c) for c in df.columns],
        unexpected_columns=unexpected,
        missing_expected_columns=missing,
        file_size_bytes=path.stat().st_size,
    )
    logger.info("Loaded '%s': %d rows, %d columns from %s", spec.logical_name, audit.row_count, len(audit.columns), path)
    return df, audit
