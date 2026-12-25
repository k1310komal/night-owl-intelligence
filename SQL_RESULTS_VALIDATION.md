# SQL Results Validation — Zippto Night Owl (Phase 3)

Independent Python computation directly over `data/processed/*.csv` cross-checked against live SQL execution (`sql/business_questions.sql`).

| Metric | SQL Result | Independent Python | Diff | Tolerance | Status |
| --- | ---: | ---: | ---: | ---: | --- |
| Q01 Delivered Orders | 316981 | 316981 | 0.0000 | 0 | PASS |
| Q02 Net GMV Bengaluru | 32123771.74 | 32123771.74 | 0.0000 | 0.01 | PASS |
| Q02 Net GMV Mumbai | 29164027.49 | 29164027.49 | 0.0000 | 0.01 | PASS |
| Q02 Net GMV Gurugram | 17017372.66 | 17017372.66 | 0.0000 | 0.01 | PASS |
| Q02 Net GMV Hyderabad | 16815852.52 | 16815852.52 | 0.0000 | 0.01 | PASS |
| Q03 Night Order Share (%) | 16.89 | 16.89 | 0.0000 | 0.01 | PASS |
| Q04 Night AOV (₹) | 475.08 | 475.08 | 0.0000 | 0.01 | PASS |
| Q04 Day AOV (₹) | 575.3 | 575.3 | 0.0000 | 0.01 | PASS |
| Q05 Night On-Time (%) | 80.31 | 80.31 | 0.0000 | 0.01 | PASS |
| Q05 Day On-Time (%) | 66.58 | 66.58 | 0.0000 | 0.01 | PASS |
| Q06 Night CM Total (₹) | -631513.38 | -631513.38 | 0.0000 | 0.05 | PASS |
| Q06 Night CM/Order (₹) | -21.52 | -21.52 | 0.0000 | 0.01 | PASS |
| Q08 Night Repeat Rate (%) | 85.72 | 85.72 | 0.0000 | 0.01 | PASS |
| Q09 Night Refund Rate (%) | 2.72 | 2.72 | 0.0000 | 0.01 | PASS |
| Q09 Day Refund Rate (%) | 1.81 | 1.81 | 0.0000 | 0.01 | PASS |
| Q12 Control Orders/User | 0.6501 | 0.6501 | 0.0000 | 0.0001 | PASS |
| Q12 Treatment Orders/User | 0.7467 | 0.7467 | 0.0000 | 0.0001 | PASS |

## Integrity Assertions (`sql/data_quality_queries.sql`)

| Check | Failed Rows | Status |
| --- | ---: | --- |
| `pk_unique_fact_orders` | 0 | PASS |
| `pk_unique_dim_customers` | 0 | PASS |
| `pk_unique_dim_stores` | 0 | PASS |
| `pk_unique_dim_riders` | 0 | PASS |
| `pk_unique_assignments` | 0 | PASS |
| `non_test_orphan_customer` | 0 | PASS |
| `orphan_store` | 0 | PASS |
| `orphan_rider` | 0 | PASS |
| `unmatched_refund_parent` | 0 | PASS |
| `unexpected_city_value` | 0 | PASS |
| `store_night_spine_completeness` | 0 | PASS |

## Container Runtime Note

- `duckdb` and `pandas` are not installed in this preview container; SQL execution ran on the ANSI-equivalent SQLite relational mirror (`database/zippto_mirror.sqlite`) loaded with the exact same schema and data.
- Independent reconciliation ran in Python 3.11 stdlib over raw CSVs rather than Pandas.
- Local DuckDB build command: `pip install duckdb pandas && python3 -m src.database --init`.
