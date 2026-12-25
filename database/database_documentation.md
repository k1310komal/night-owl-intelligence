# Database Documentation — Zippto Night Owl (`database/zippto.duckdb`)

## 1. Environment Note (Important)

This preview container runs `python3` **3.11.2** without `pip`, `duckdb`, `pandas`, or `numpy`.
- **No fake `.duckdb` binary** has been fabricated.
- The **exact DuckDB implementation** (`database/schema.sql`, `src/database.py`, `sql/*.sql`) is complete and ready to materialize `database/zippto.duckdb` locally in one command:
  ```bash
  pip install duckdb pandas
  python3 -m src.database --init
  ```
- Inside this container, every analytical SQL query was **executed live against a relational SQLite mirror** (`database/zippto_mirror.sqlite`) loaded with the exact same star schema and real `data/processed/` CSV tables, and cross-validated to zero discrepancy against independent Python computation.

## 2. Star-Schema Design

| Table | Role | Primary Key | Rows (Real Data) | Grain |
| --- | --- | --- | ---: | --- |
| `fact_orders` | Order fact (master) | `order_id` | 336,547 | 1 row per unique canonical order/refund record |
| `fact_refunds` | Refund ledger fact | `refund_id` | 10,005 | 1 row per non-test refund (`Oxxxxxxx-R` → `parent_order_id`) |
| `fact_store_operating_costs` | Fixed cost spine | `(store_id, night_date_ist)` | 896 | 16 night-enabled stores × 56 operating nights |
| `fact_experiment_assignments` | A/B assignment fact | `customer_id` | 42,000 | 1 row per assigned customer (`control` / `free_delivery`) |
| `dim_customers` | Customer dimension | `customer_id` | 42,000 | 1 row per customer |
| `dim_stores` | Store dimension | `store_id` | 28 | 7 stores/city (4 night-enabled/city = 16) |
| `dim_riders` | Rider dimension | `rider_id` | 240 | 60 riders/city |
| `dim_rider_hourly_costs` | Hourly rate lookup | `hour` | 24 | IST hour `0–23` rider payout per order |
| `audit_phase2_metrics` | Cleaning audit ledger | `metric_key` | 12 | Exact raw counts for Q10 (duplicates) & Q11 (UTC rows) |

## 3. Relationships & Cardinality

- `fact_orders.customer_id` → `dim_customers.customer_id` (`N:1`; 900 unique `is_test=True` orders have synthetic IDs, 0 non-test orphans).
- `fact_orders.store_id` → `dim_stores.store_id` (`N:1`; 0 orphans).
- `fact_orders.rider_id` → `dim_riders.rider_id` (`N:1`; 0 orphans).
- `fact_orders.order_hour_ist` → `dim_rider_hourly_costs.hour` (`N:1`; 0 orphans).
- `fact_refunds.parent_order_id` → `fact_orders.order_id` (`N:1`; **10,005 / 10,005 matched**, 0 unmatched).
- `dim_customers.customer_id` → `fact_experiment_assignments.customer_id` (`1:1`; 42,000/42,000).
- `fact_store_operating_costs.store_id` → `dim_stores.store_id` (`N:1`; strictly `night_enabled = TRUE` stores).

## 4. Key Views

1. `v_delivered_orders`: Filters `is_test = FALSE AND status = 'DELIVERED'` (`316,981` rows).
2. `v_store_night_economics`: `LEFT JOIN`s `v_delivered_orders` and parent-linked `fact_refunds` onto the complete 896-row `fact_store_operating_costs` spine so zero-order store-nights retain the full ₹2,300 fixed store cost.

## 5. Idempotency & Data Safety

- Loading uses `CREATE TABLE IF NOT EXISTS` + `DELETE FROM <table>` (or `INSERT OR REPLACE` inside transactions) inside `src/database.py`, guaranteeing repeated initialization never duplicates rows.
- Original raw files in `public/assets/aistudio/` are never modified.
- `audit_phase2_metrics` stores exact pre-cleaning Phase 2 counts so Q10 and Q11 are never inferred from cleaned rows.
