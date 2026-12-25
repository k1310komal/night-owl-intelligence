#!/usr/bin/env python3
"""Local DuckDB database builder & read-only query manager for Zippto Night Owl.

Run locally after installing duckdb:
    pip install duckdb
    python3 database/db_manager.py --build
    python3 database/db_manager.py --validate
"""

from __future__ import annotations

import argparse
from pathlib import Path

DB_PATH = Path("database/zippto.duckdb")
DDL_SQL = Path("sql/ddl/01_schema_and_spine.sql")
VALIDATION_SQL = Path("sql/validation/01_data_quality_assertions.sql")


def build_database(db_path: Path = DB_PATH) -> None:
    import duckdb

    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    try:
        con.execute(DDL_SQL.read_text(encoding="utf-8"))
        print(f"Built DuckDB database at {db_path}")
    finally:
        con.close()


def validate_database(db_path: Path = DB_PATH) -> None:
    import duckdb

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        sql_text = VALIDATION_SQL.read_text(encoding="utf-8")
        for stmt in [s.strip() for s in sql_text.split(";") if s.strip()]:
            rows = con.execute(stmt).fetchall()
            for check_name, failed in rows:
                status = "PASS" if failed == 0 else "FAIL"
                print(f"[{status}] {check_name}: failed_rows={failed}")
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage Zippto Night Owl DuckDB database.")
    parser.add_argument("--build", action="store_true", help="Load processed CSVs and create views.")
    parser.add_argument("--validate", action="store_true", help="Run SQL data-quality assertions.")
    parser.add_argument("--db-path", type=Path, default=DB_PATH)
    args = parser.parse_args()
    if args.build:
        build_database(args.db_path)
    if args.validate:
        validate_database(args.db_path)
    if not args.build and not args.validate:
        parser.print_help()


if __name__ == "__main__":
    main()
