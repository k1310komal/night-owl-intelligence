"""Schema Discovery & Read-Only SQL Safety Validator (Phase 6).

Introspects the live DuckDB database (when materialized) or the verified SQLite
analytical mirror, and enforces strict read-only SELECT validation against the
actual discovered tables and columns before any query executes.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DUCKDB_PATH = Path("database/zippto.duckdb")
DEFAULT_SQLITE_PATH = Path("database/zippto_mirror.sqlite")
DEFAULT_ROW_LIMIT = 100
MAX_ROW_LIMIT = 250

# Forbidden keywords (checked after stripping comments and string literals)
FORBIDDEN_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "REPLACE",
    "TRUNCATE", "MERGE", "GRANT", "REVOKE", "ATTACH", "DETACH", "PRAGMA",
    "COPY", "EXPORT", "IMPORT", "VACUUM", "REINDEX", "LOAD", "INSTALL",
    "CALL", "EXECUTE", "EXEC", "INTO", "SYSTEM", "SHELL",
    "READ_CSV", "READ_CSV_AUTO", "WRITE_CSV", "READ_PARQUET", "READ_JSON",
    "SQLITE_MASTER", "SQLITE_TEMP_MASTER", "SQLITE_SCHEMA", "SQLITE_TEMP_SCHEMA",
    "LOAD_EXTENSION", "PG_SLEEP", "BENCHMARK",
}

# Verified join graph documentation for LLM/planner schema grounding
TABLE_RELATIONSHIPS = [
    {"from": "fact_orders.customer_id", "to": "dim_customers.customer_id", "type": "many-to-one"},
    {"from": "fact_orders.store_id", "to": "dim_stores.store_id", "type": "many-to-one"},
    {"from": "fact_orders.rider_id", "to": "dim_riders.rider_id", "type": "many-to-one"},
    {"from": "fact_orders.customer_id", "to": "fact_experiment_assignments.customer_id", "type": "many-to-one"},
    {"from": "fact_orders.order_hour_ist", "to": "dim_rider_hourly_costs.hour", "type": "many-to-one"},
    {"from": "fact_refunds.parent_order_id", "to": "fact_orders.order_id", "type": "many-to-one (0 fan-out when aggregated first)"},
    {"from": "fact_store_operating_costs.store_id", "to": "dim_stores.store_id", "type": "many-to-one"},
]

SQL_KEYWORDS = {
    "SELECT", "FROM", "WHERE", "GROUP", "BY", "HAVING", "ORDER", "LIMIT", "OFFSET",
    "AS", "ON", "AND", "OR", "NOT", "IN", "IS", "NULL", "TRUE", "FALSE", "LIKE",
    "ILIKE", "BETWEEN", "CASE", "WHEN", "THEN", "ELSE", "END", "JOIN", "INNER",
    "LEFT", "RIGHT", "FULL", "OUTER", "CROSS", "UNION", "ALL", "DISTINCT", "WITH",
    "ASC", "DESC", "NULLS", "FIRST", "LAST", "CAST", "TRY_CAST", "COALESCE",
    "NULLIF", "IFNULL", "IIF", "EXISTS", "OVER", "PARTITION", "ROWS", "RANGE",
    "UNBOUNDED", "PRECEDING", "FOLLOWING", "CURRENT", "ROW", "FILTER", "INTEGER",
    "INT", "BIGINT", "REAL", "FLOAT", "DOUBLE", "NUMERIC", "DECIMAL", "TEXT",
    "VARCHAR", "BOOLEAN", "DATE", "TIMESTAMP", "SUBSTR", "SUBSTRING", "LEFT",
    "RIGHT", "LENGTH", "LOWER", "UPPER", "TRIM", "LTRIM", "RTRIM", "ROUND",
    "ABS", "FLOOR", "CEIL", "SQRT", "POW", "POWER", "COUNT", "SUM", "AVG", "MIN",
    "MAX", "TOTAL", "STRFTIME", "DATE_TRUNC", "EXTRACT", "EPOCH", "YEAR", "MONTH",
    "DAY", "HOUR", "DOW", "WEEK", "GLOB", "COLLATE", "NOCASE", "RANK", "DENSE_RANK",
    "ROW_NUMBER", "NTILE", "LAG", "LEAD", "PERCENT_RANK", "CUM_DIST", "STDDEV",
    "VARIANCE", "MEDIAN", "QUANTILE_CONT", "GROUP_CONCAT", "STRING_AGG", "PRINTF",
    "USING", "NATURAL", "RECURSIVE",
}


class SQLValidationError(ValueError):
    """Raised when a candidate SQL query violates read-only or schema safety rules."""


def detect_backend(
    duckdb_path: Path = DEFAULT_DUCKDB_PATH,
    sqlite_path: Path = DEFAULT_SQLITE_PATH,
) -> tuple[str, Path]:
    """Choose DuckDB if package and file are available; otherwise use the verified SQLite mirror."""
    if duckdb_path.exists():
        try:
            import duckdb  # type: ignore[import-not-found]  # noqa: F401
            return ("duckdb", duckdb_path)
        except ImportError:
            pass
    if sqlite_path.exists():
        return ("sqlite_mirror", sqlite_path)
    raise FileNotFoundError(
        "Neither database/zippto.duckdb (with duckdb installed) nor database/zippto_mirror.sqlite is available."
    )


def discover_schema(
    duckdb_path: Path = DEFAULT_DUCKDB_PATH,
    sqlite_path: Path = DEFAULT_SQLITE_PATH,
) -> dict[str, Any]:
    """Dynamically introspect tables, views, columns, types, and row counts from the active DB."""
    backend, db_path = detect_backend(duckdb_path=duckdb_path, sqlite_path=sqlite_path)
    objects: dict[str, dict[str, Any]] = {}

    if backend == "duckdb":
        import duckdb  # type: ignore[import-not-found]
        con = duckdb.connect(str(db_path), read_only=True)
        try:
            rows = con.execute(
                """
                SELECT table_name, table_type
                FROM information_schema.tables
                WHERE table_schema = 'main'
                ORDER BY table_type, table_name
                """
            ).fetchall()
            for name, ttype in rows:
                cols_raw = con.execute(
                    """
                    SELECT column_name, data_type
                    FROM information_schema.columns
                    WHERE table_schema = 'main' AND table_name = ?
                    ORDER BY ordinal_position
                    """,
                    [name],
                ).fetchall()
                cnt = int(con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0])
                objects[name] = {
                    "type": "view" if "VIEW" in str(ttype).upper() else "table",
                    "row_count": cnt,
                    "columns": [{"name": c[0], "type": str(c[1])} for c in cols_raw],
                }
        finally:
            con.close()
    else:
        uri = f"file:{db_path.resolve()}?mode=ro"
        con = sqlite3.connect(uri, uri=True)
        try:
            rows = con.execute(
                "SELECT name, type FROM sqlite_master WHERE type IN ('table', 'view') ORDER BY type, name"
            ).fetchall()
            for name, ttype in rows:
                if name.startswith("sqlite_"):
                    continue
                cols_raw = con.execute(f'PRAGMA table_info("{name}")').fetchall()
                cnt = int(con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0])
                objects[name] = {
                    "type": ttype,
                    "row_count": cnt,
                    "columns": [{"name": c[1], "type": c[2] or "DERIVED"} for c in cols_raw],
                }
        finally:
            con.close()

    return {
        "backend": backend,
        "database_path": str(db_path),
        "objects": objects,
        "relationships": TABLE_RELATIONSHIPS,
        "time_rules": {
            "timezone": "IST (Asia/Kolkata, +05:30)",
            "night_window": "00:00 inclusive to 04:00 exclusive IST (order_hour_ist IN (0, 1, 2, 3))",
            "day_window": "04:00 inclusive to 24:00 exclusive IST (order_hour_ist >= 4)",
            "night_owl_launch": "2026-09-28 (is_post_launch = 1)",
            "operating_window": "2026-08-03 to 2026-11-22 (112 days / 16 weeks; 56 post-launch nights)",
            "fixed_night_store_cost_inr": 2300.0,
            "packaging_cost_per_order_inr": 7.0,
            "gross_margin_on_goods": 0.22,
            "refund_rule": "All 10,005 non-test REFUNDED rows (-R) join 100% to parent DELIVERED order_id via fact_refunds.parent_order_id",
        },
    }


def schema_prompt_summary(schema: dict[str, Any]) -> str:
    """Format compact live schema + relationships for LLM prompt grounding."""
    lines = [f"Database backend: {schema['backend']} ({schema['database_path']})"]
    lines.append("Available tables and views (ONLY use these exact names and columns):")
    for name, meta in schema["objects"].items():
        cols = ", ".join(f"{c['name']}({c['type']})" for c in meta["columns"])
        lines.append(f"- {name} [{meta['type']}, {meta['row_count']:,} rows]: {cols}")
    lines.append("\nVerified relationships:")
    for rel in schema["relationships"]:
        lines.append(f"- {rel['from']} -> {rel['to']} ({rel['type']})")
    lines.append("\nBusiness rules:")
    for k, v in schema["time_rules"].items():
        lines.append(f"- {k}: {v}")
    return "\n".join(lines)


def _strip_comments_and_literals(sql: str) -> str:
    """Remove SQL comments and single-quoted string literals so validation never false-triggers."""
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        # Line comment --
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            i += 2
            while i < n and sql[i] != "\n":
                i += 1
            out.append(" ")
            continue
        # Block comment /* ... */
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            i += 2
            while i + 1 < n and not (sql[i] == "*" and sql[i + 1] == "/"):
                i += 1
            i += 2
            out.append(" ")
            continue
        # Single-quoted string literal
        if ch == "'":
            i += 1
            while i < n:
                if sql[i] == "'" and i + 1 < n and sql[i + 1] == "'":
                    i += 2
                    continue
                if sql[i] == "'":
                    i += 1
                    break
                i += 1
            out.append(" 'LIT' ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_trailing_semicolon(sql: str) -> str:
    s = sql.strip()
    while s.endswith(";"):
        s = s[:-1].strip()
    return s


def _extract_cte_names(cleaned_sql: str) -> set[str]:
    """Extract CTE names defined in WITH cte1 AS (...), cte2 AS (...)."""
    if not re.match(r"^\s*WITH\b", cleaned_sql, flags=re.IGNORECASE):
        return set()
    ctes: set[str] = set()
    for m in re.finditer(r"(?:\bWITH\b|,)\s*(?:RECURSIVE\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(", cleaned_sql, flags=re.IGNORECASE):
        ctes.add(m.group(1).lower())
    return ctes


def _extract_referenced_tables(cleaned_sql: str, valid_tables: set[str], ctes: set[str]) -> tuple[list[str], dict[str, str]]:
    """Extract table/view names after FROM / JOIN and map aliases -> table name."""
    tables: list[str] = []
    aliases: dict[str, str] = {}
    # Match FROM/JOIN followed by identifier (not subquery paren)
    pattern = re.compile(
        r"\b(?:FROM|JOIN)\s+([`\"]?[a-zA-Z_][a-zA-Z0-9_\.]*[`\"]?)(?:\s+(?:AS\s+)?([a-zA-Z_][a-zA-Z0-9_]*))?",
        flags=re.IGNORECASE,
    )
    reserved_after_table = {
        "WHERE", "GROUP", "ORDER", "HAVING", "LIMIT", "OFFSET", "JOIN", "INNER",
        "LEFT", "RIGHT", "FULL", "OUTER", "CROSS", "ON", "UNION", "INTERSECT",
        "EXCEPT", "SET", "VALUES", "AS", "SELECT", "WITH", "WHEN", "USING",
        "NATURAL", "WINDOW",
    }
    for m in pattern.finditer(cleaned_sql):
        raw_tbl = m.group(1).strip('"`')
        # Handle schema-qualified names like main.fact_orders
        tbl_name = raw_tbl.split(".")[-1]
        tbl_lower = tbl_name.lower()
        tables.append(tbl_lower)
        alias = m.group(2)
        if alias and alias.upper() not in reserved_after_table:
            aliases[alias.lower()] = tbl_lower
        aliases[tbl_lower] = tbl_lower
    return tables, aliases


def _extract_declared_aliases(cleaned_sql: str) -> set[str]:
    """Collect SELECT expression aliases (`AS alias`) so ORDER BY/HAVING references validate cleanly."""
    declared: set[str] = set()
    for m in re.finditer(r"\bAS\s+([`\"]?[a-zA-Z_][a-zA-Z0-9_]*[`\"]?)", cleaned_sql, flags=re.IGNORECASE):
        declared.add(m.group(1).strip('"`').lower())
    return declared


def validate_sql(
    sql: str,
    schema: dict[str, Any],
    default_limit: int = DEFAULT_ROW_LIMIT,
    max_limit: int = MAX_ROW_LIMIT,
) -> str:
    """Validate that SQL is read-only, references only real schema tables/columns, and has a safe LIMIT."""
    if not sql or not sql.strip():
        raise SQLValidationError("SQL query is empty.")

    raw_sql = _strip_trailing_semicolon(sql)
    cleaned = _strip_comments_and_literals(raw_sql)

    # 1. Block multi-statement SQL
    if ";" in cleaned:
        raise SQLValidationError("Multiple SQL statements are not allowed. Submit a single read-only SELECT query.")

    # 2. Must start with SELECT or WITH
    if not re.match(r"^\s*(SELECT|WITH)\b", cleaned, flags=re.IGNORECASE):
        raise SQLValidationError("Only read-only SELECT (or WITH ... SELECT) queries are permitted.")

    # 3. Block forbidden mutating/admin keywords
    tokens = re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", cleaned)
    upper_tokens = {t.upper() for t in tokens}
    blocked = sorted(upper_tokens & FORBIDDEN_KEYWORDS)
    if blocked:
        raise SQLValidationError(f"Blocked forbidden SQL keyword(s): {', '.join(blocked)}. Only read-only analytics queries are allowed.")

    # 4. Validate referenced tables against live DB schema (allowing CTEs)
    objects: dict[str, dict[str, Any]] = schema["objects"]
    valid_tables_lower = {name.lower(): name for name in objects}
    table_cols_lower = {
        name.lower(): {c["name"].lower() for c in meta["columns"]}
        for name, meta in objects.items()
    }
    all_valid_cols = set().union(*table_cols_lower.values()) if table_cols_lower else set()

    ctes = _extract_cte_names(cleaned)
    ref_tables, aliases = _extract_referenced_tables(cleaned, set(valid_tables_lower), ctes)

    if not ref_tables:
        raise SQLValidationError("Query must reference at least one valid database table or view.")

    unknown_tables = [t for t in ref_tables if t not in valid_tables_lower and t not in ctes]
    if unknown_tables:
        available = ", ".join(sorted(objects.keys()))
        raise SQLValidationError(
            f"Unknown table(s): {', '.join(sorted(set(unknown_tables)))}. Available tables/views: {available}"
        )

    # 5. Validate qualified column references (e.g. o.nonexistent_col)
    for m in re.finditer(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)\b", cleaned):
        prefix, col = m.group(1).lower(), m.group(2).lower()
        if prefix in ("main",):
            continue
        target_tbl = aliases.get(prefix)
        if target_tbl and target_tbl in table_cols_lower:
            if col not in table_cols_lower[target_tbl]:
                valid_c = ", ".join(sorted(table_cols_lower[target_tbl]))
                raise SQLValidationError(
                    f"Unknown column '{prefix}.{col}' on table '{valid_tables_lower[target_tbl]}'. Valid columns: {valid_c}"
                )

    # 6. Validate unqualified non-keyword identifiers inside WHERE / GROUP BY / ORDER BY
    # (Skip CTE queries from overly strict unqualified check since CTEs expose derived aliases)
    declared_aliases = _extract_declared_aliases(cleaned)
    # Build allowed columns from referenced real tables
    ref_real_tables = [t for t in ref_tables if t in table_cols_lower]
    if not ctes and ref_real_tables:
        allowed_cols = set().union(*(table_cols_lower[t] for t in ref_real_tables))
        # Check identifiers in WHERE, GROUP BY, ORDER BY clauses
        clause_matches = re.findall(
            r"\b(?:WHERE|GROUP\s+BY|ORDER\s+BY)\b(.*?)(?=\b(?:GROUP\s+BY|HAVING|ORDER\s+BY|LIMIT|OFFSET|UNION|$)\b)",
            cleaned,
            flags=re.IGNORECASE | re.DOTALL,
        )
        for clause in clause_matches:
            # Skip qualified `alias.col` pairs already checked above
            clause_no_qual = re.sub(r"\b[a-zA-Z_][a-zA-Z0-9_]*\.[a-zA-Z_][a-zA-Z0-9_]*\b", " ", clause)
            clause_no_lit = re.sub(r"'LIT'", " ", clause_no_qual)
            # Skip function names followed by '('
            clause_no_fn = re.sub(r"\b[a-zA-Z_][a-zA-Z0-9_]*\s*(?=\()", " ", clause_no_lit)
            for ident in re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", clause_no_fn):
                il = ident.lower()
                iu = ident.upper()
                if iu in SQL_KEYWORDS or il in declared_aliases or il in allowed_cols or il in aliases or il == "lit":
                    continue
                if il not in all_valid_cols:
                    raise SQLValidationError(
                        f"Unknown column '{ident}' in query. Available columns in {', '.join(ref_real_tables)}: {', '.join(sorted(allowed_cols))}"
                    )

    # 7. Enforce safe LIMIT cap
    limit_match = re.search(r"\bLIMIT\s+(\d+)\b", cleaned, flags=re.IGNORECASE)
    if limit_match:
        lim_val = int(limit_match.group(1))
        if lim_val > max_limit:
            raw_sql = re.sub(
                r"\bLIMIT\s+\d+\b",
                f"LIMIT {max_limit}",
                raw_sql,
                count=1,
                flags=re.IGNORECASE,
            )
    else:
        raw_sql = f"{raw_sql}\nLIMIT {default_limit}"

    return raw_sql


def adapt_sql_for_sqlite(sql: str) -> str:
    """Adapt standard ANSI/DuckDB read-only idioms to SQLite dialect cleanly."""
    s = sql
    # Boolean literals outside single quotes
    s = re.sub(r"\bTRUE\b", "1", s, flags=re.IGNORECASE)
    s = re.sub(r"\bFALSE\b", "0", s, flags=re.IGNORECASE)
    # LEFT(x, n) -> SUBSTR(x, 1, n)
    s = re.sub(r"\bLEFT\s*\(([^,]+),\s*([^)]+)\)", r"SUBSTR(\1, 1, \2)", s, flags=re.IGNORECASE)
    # DuckDB ILIKE -> LIKE (SQLite LIKE is ASCII case-insensitive)
    s = re.sub(r"\bILIKE\b", "LIKE", s, flags=re.IGNORECASE)
    return s


def execute_readonly_sql(
    sql: str,
    schema: dict[str, Any] | None = None,
    duckdb_path: Path = DEFAULT_DUCKDB_PATH,
    sqlite_path: Path = DEFAULT_SQLITE_PATH,
    default_limit: int = DEFAULT_ROW_LIMIT,
) -> dict[str, Any]:
    """Validate and execute a read-only SQL query against DuckDB or SQLite mirror."""
    active_schema = schema or discover_schema(duckdb_path=duckdb_path, sqlite_path=sqlite_path)
    validated_sql = validate_sql(sql, active_schema, default_limit=default_limit)
    backend = active_schema["backend"]
    db_path = Path(active_schema["database_path"])

    if backend == "duckdb":
        import duckdb  # type: ignore[import-not-found]
        con = duckdb.connect(str(db_path), read_only=True)
        try:
            cur = con.execute(validated_sql)
            cols = [d[0] for d in (cur.description or [])]
            raw_rows = cur.fetchall()
        finally:
            con.close()
    else:
        exec_sql = adapt_sql_for_sqlite(validated_sql)
        uri = f"file:{db_path.resolve()}?mode=ro"
        con = sqlite3.connect(uri, uri=True)
        try:
            cur = con.execute(exec_sql)
            cols = [d[0] for d in (cur.description or [])]
            raw_rows = cur.fetchall()
        finally:
            con.close()

    rows: list[list[Any]] = []
    for r in raw_rows:
        row_out = []
        for val in r:
            if isinstance(val, float):
                row_out.append(round(val, 4))
            else:
                row_out.append(val)
        rows.append(row_out)

    return {
        "backend": backend,
        "sql": validated_sql,
        "columns": cols,
        "rows": rows,
        "row_count": len(rows),
    }
