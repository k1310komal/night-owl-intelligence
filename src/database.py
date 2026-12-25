#!/usr/bin/env python3
"""Reusable DuckDB database module for Zippto Night Owl (Phase 3).

Provides safe, repeatable, idempotent database initialization, CSV loading,
parameterized SQL execution, Pandas DataFrame fetching, and resource cleanup.

Local CLI usage (after installing duckdb and pandas):
    pip install duckdb pandas
    python3 -m src.database --init
"""

from __future__ import annotations

import argparse
import json
import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

logger = logging.getLogger("zippto_database")

DEFAULT_DB_PATH = Path("database/zippto.duckdb")
DEFAULT_SCHEMA_PATH = Path("database/schema.sql")
DEFAULT_PROCESSED_DIR = Path("data/processed")
DEFAULT_DQ_REPORT_PATH = Path("reports/artifacts/DATA_QUALITY_REPORT.json")
NIGHT_STORE_COST_INR = 2300.0


class DatabaseError(RuntimeError):
    """Raised when DuckDB initialization, loading, or querying fails."""


def _require_duckdb() -> Any:
    try:
        import duckdb  # type: ignore[import-not-found]
    except ImportError as exc:
        raise DatabaseError(
            "The 'duckdb' package is not installed in this Python environment. "
            "Install it locally with: pip install duckdb pandas"
        ) from exc
    return duckdb


def connect_duckdb(db_path: Path = DEFAULT_DB_PATH, read_only: bool = False) -> Any:
    """Open a DuckDB connection, creating parent directories for read-write mode."""
    duckdb = _require_duckdb()
    if not read_only:
        db_path.parent.mkdir(parents=True, exist_ok=True)
    elif not db_path.exists():
        raise DatabaseError(f"DuckDB file not found at '{db_path}'. Run initialize_database() first.")
    try:
        return duckdb.connect(str(db_path), read_only=read_only)
    except Exception as exc:
        raise DatabaseError(f"Failed to connect to DuckDB at '{db_path}': {exc}") from exc


@contextmanager
def db_session(db_path: Path = DEFAULT_DB_PATH, read_only: bool = False) -> Iterator[Any]:
    """Context manager guaranteeing safe DuckDB connection closure."""
    con = connect_duckdb(db_path=db_path, read_only=read_only)
    try:
        yield con
    finally:
        close_connection(con)


def close_connection(con: Any) -> None:
    """Safely close a DuckDB connection without masking upstream exceptions."""
    if con is not None:
        try:
            con.close()
        except Exception as exc:
            logger.warning("Error closing DuckDB connection: %s", exc)


def create_tables(con: Any, schema_path: Path = DEFAULT_SCHEMA_PATH) -> None:
    """Execute schema DDL idempotently to create tables and analytical views."""
    if not schema_path.exists():
        raise DatabaseError(f"Schema file not found: {schema_path}")
    try:
        ddl = schema_path.read_text(encoding="utf-8")
        con.execute(ddl)
    except Exception as exc:
        raise DatabaseError(f"Failed to create schema from '{schema_path}': {exc}") from exc


def load_processed_datasets(
    con: Any,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    dq_report_path: Path = DEFAULT_DQ_REPORT_PATH,
) -> dict[str, int]:
    """Idempotently replace all analytical tables from Phase 2 processed CSVs.

    Never appends duplicate rows across repeat executions.
    """
    required = {
        "cleaned_customers.csv": "dim_customers",
        "cleaned_stores.csv": "dim_stores",
        "cleaned_riders.csv": "dim_riders",
        "cleaned_cost_rider_by_hour.csv": "dim_rider_hourly_costs",
        "cleaned_experiment_assignment.csv": "fact_experiment_assignments",
        "cleaned_orders.csv": "fact_orders",
        "store_night_unit_economics.csv": "fact_store_operating_costs",
    }
    for fname in required:
        if not (processed_dir / fname).exists():
            raise DatabaseError(f"Missing processed file: {processed_dir / fname}")

    counts: dict[str, int] = {}
    try:
        con.execute("BEGIN TRANSACTION")
        for tbl in (
            "fact_refunds",
            "fact_store_operating_costs",
            "fact_orders",
            "fact_experiment_assignments",
            "dim_rider_hourly_costs",
            "dim_riders",
            "dim_stores",
            "dim_customers",
            "audit_phase2_metrics",
        ):
            con.execute(f"DELETE FROM {tbl}")

        con.execute(
            f"INSERT INTO dim_customers SELECT customer_id, city, CAST(signup_date AS DATE) "
            f"FROM read_csv_auto('{(processed_dir / 'cleaned_customers.csv').as_posix()}', header=true)"
        )
        con.execute(
            f"INSERT INTO dim_stores SELECT store_id, city, CAST(night_enabled AS BOOLEAN) "
            f"FROM read_csv_auto('{(processed_dir / 'cleaned_stores.csv').as_posix()}', header=true)"
        )
        con.execute(
            f"INSERT INTO dim_riders SELECT rider_id, city "
            f"FROM read_csv_auto('{(processed_dir / 'cleaned_riders.csv').as_posix()}', header=true)"
        )
        con.execute(
            f"INSERT INTO dim_rider_hourly_costs SELECT CAST(hour AS INTEGER), CAST(rider_cost_per_order AS DOUBLE) "
            f"FROM read_csv_auto('{(processed_dir / 'cleaned_cost_rider_by_hour.csv').as_posix()}', header=true)"
        )
        con.execute(
            f"INSERT INTO fact_experiment_assignments SELECT customer_id, experiment_group, CAST(assigned_at AS DATE) "
            f"FROM read_csv_auto('{(processed_dir / 'cleaned_experiment_assignment.csv').as_posix()}', header=true)"
        )
        con.execute(
            f"""
            INSERT INTO fact_orders
            SELECT
                order_id, customer_id, store_id, rider_id, city,
                created_at_ist,
                CAST(order_date_ist AS DATE),
                CAST(order_hour_ist AS INTEGER),
                source_system, status,
                CAST(gmv AS DOUBLE),
                CAST(discount AS DOUBLE),
                CAST(delivery_fee AS DOUBLE),
                NULLIF(promo_code, ''),
                CAST(NULLIF(CAST(promised_minutes AS VARCHAR), '') AS INTEGER),
                CAST(NULLIF(CAST(delivered_minutes AS VARCHAR), '') AS DOUBLE),
                CAST(is_test AS BOOLEAN),
                CAST(is_night_order AS BOOLEAN),
                CAST(is_post_launch AS BOOLEAN),
                NULLIF(experiment_group, ''),
                CAST(store_night_enabled AS BOOLEAN),
                CAST(net_revenue AS DOUBLE),
                CAST(rider_cost AS DOUBLE),
                CAST(packaging_cost AS DOUBLE),
                CAST(cm_pre_store_cost AS DOUBLE)
            FROM read_csv_auto('{(processed_dir / 'cleaned_orders.csv').as_posix()}', header=true, nullstr='')
            """
        )

        # Populate normalized refund ledger (Oxxxxxxx-R -> parent Oxxxxxxx)
        con.execute(
            """
            INSERT INTO fact_refunds
            SELECT
                order_id AS refund_id,
                CASE WHEN order_id LIKE '%-R' THEN LEFT(order_id, LENGTH(order_id) - 2) ELSE order_id END AS parent_order_id,
                customer_id,
                store_id,
                city,
                created_at_ist AS refund_created_at_ist,
                order_date_ist AS refund_date_ist,
                order_hour_ist AS refund_hour_ist,
                ABS(gmv) AS refunded_gmv,
                is_test
            FROM fact_orders
            WHERE status = 'REFUNDED'
              AND is_test = FALSE
            """
        )

        # Complete store-night cost spine (retains zero-order nights explicitly)
        con.execute(
            f"""
            INSERT INTO fact_store_operating_costs
            SELECT
                store_id,
                city,
                CAST(night_date_ist AS DATE),
                CAST(night_store_cost AS DOUBLE)
            FROM read_csv_auto('{(processed_dir / 'store_night_unit_economics.csv').as_posix()}', header=true)
            """
        )

        # Load Phase 2 raw-level audit metrics for Q10 & Q11 (never inferred from cleaned rows)
        if dq_report_path.exists():
            dq = json.loads(dq_report_path.read_text(encoding="utf-8"))
            ov = dq["overall_summary"]
            audit_rows = [
                ("raw_order_rows", ov["total_raw_rows"], str(dq_report_path), "Unmodified raw CSV rows"),
                ("exact_duplicate_rows_removed", ov["exact_duplicate_rows_removed"], str(dq_report_path), "Identical full-row duplicates removed"),
                ("alias_tz_duplicates_resolved", ov["canonical_alias_tz_duplicates_resolved"], str(dq_report_path), "Cross-system/city-alias duplicate order IDs resolved"),
                ("total_duplicate_rows_removed", ov["exact_duplicate_rows_removed"] + ov["canonical_alias_tz_duplicates_resolved"], str(dq_report_path), "Exact + alias/TZ duplicate order rows removed (Q10)"),
                ("raw_rows_with_utc_timestamps", ov["utc_timestamps_converted_to_ist"], str(dq_report_path), "Raw legacy_pos rows carrying UTC 'Z' timestamps (Q11)"),
                ("raw_rows_with_app_naive_ist", ov["app_naive_timestamps_treated_as_ist"], str(dq_report_path), "Raw app rows carrying naive IST timestamps"),
                ("canonical_unique_orders", ov["total_canonical_unique_orders"], str(dq_report_path), "Unique canonical order_id rows"),
                ("test_orders_unique", ov["test_orders_unique"], str(dq_report_path), "Unique is_test=True orders excluded from analytics"),
            ]
            con.executemany(
                "INSERT INTO audit_phase2_metrics VALUES (?, ?, ?, ?)",
                audit_rows,
            )

        con.execute("COMMIT")
        for tbl in (
            "dim_customers", "dim_stores", "dim_riders", "dim_rider_hourly_costs",
            "fact_experiment_assignments", "fact_orders", "fact_refunds",
            "fact_store_operating_costs", "audit_phase2_metrics",
        ):
            counts[tbl] = int(con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
        return counts
    except Exception as exc:
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        raise DatabaseError(f"Failed loading processed datasets: {exc}") from exc


def execute_query(con: Any, sql: str, params: tuple[Any, ...] | list[Any] | None = None) -> list[tuple[Any, ...]]:
    """Execute a SQL statement and return fetched rows safely."""
    try:
        cur = con.execute(sql, params) if params else con.execute(sql)
        return cur.fetchall()
    except Exception as exc:
        raise DatabaseError(f"Query execution failed: {exc}") from exc


def fetch_dataframe(con: Any, sql: str, params: tuple[Any, ...] | list[Any] | None = None) -> Any:
    """Execute a SQL query and return the result as a Pandas DataFrame."""
    try:
        cur = con.execute(sql, params) if params else con.execute(sql)
        return cur.fetchdf()
    except Exception as exc:
        raise DatabaseError(f"DataFrame fetch failed: {exc}") from exc


def initialize_database(
    db_path: Path = DEFAULT_DB_PATH,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    force_reload: bool = False,
) -> dict[str, int]:
    """Initialize DuckDB idempotently; skips reloading if tables are already populated unless force_reload=True."""
    with db_session(db_path=db_path, read_only=False) as con:
        create_tables(con, schema_path=schema_path)
        existing = int(con.execute("SELECT COUNT(*) FROM fact_orders").fetchone()[0])
        if existing > 0 and not force_reload:
            return {
                tbl: int(con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
                for tbl in (
                    "dim_customers", "dim_stores", "dim_riders", "dim_rider_hourly_costs",
                    "fact_experiment_assignments", "fact_orders", "fact_refunds",
                    "fact_store_operating_costs", "audit_phase2_metrics",
                )
            }
        return load_processed_datasets(con, processed_dir=processed_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize or inspect Zippto Night Owl DuckDB database.")
    parser.add_argument("--init", action="store_true", help="Create schema and load processed CSVs.")
    parser.add_argument("--force-reload", action="store_true", help="Reload tables even if already populated.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()
    if args.init or args.force_reload:
        counts = initialize_database(db_path=args.db_path, force_reload=args.force_reload)
        print(f"Initialized {args.db_path}:")
        for tbl, cnt in counts.items():
            print(f"  {tbl}: {cnt:,}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
