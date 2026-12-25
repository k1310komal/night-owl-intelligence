# DATA_DICTIONARY.md — Zippto Night Owl

Verified schema covering raw inputs and processed analytical tables in `data/processed/`.

## 1. `cleaned_orders.csv` / `cleaned_delivered_orders.csv`

Grain: **1 row per canonical unique `order_id`** (`336,547` in master; `316,981` non-test `DELIVERED` rows in analysis-ready view).

| Column | Type | Source / Derivation | Notes |
| --- | --- | --- | --- |
| `order_id` | string | Raw | Unique primary key |
| `customer_id` | string | Raw | FK → `cleaned_customers.csv` (900 unique `is_test=True` synthetic IDs) |
| `store_id` | string | Raw | FK → `cleaned_stores.csv` |
| `rider_id` | string | Raw | FK → `cleaned_riders.csv` |
| `city` | string | Normalized | Strictly `Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad` |
| `created_at_ist` | timestamp | Derived | Canonical ISO-8601 `+05:30` (`legacy_pos` UTC shifted once; `app` naive IST preserved) |
| `order_date_ist` | date | Derived | IST calendar date `YYYY-MM-DD` |
| `order_hour_ist` | int | Derived | IST hour `0–23` |
| `source_system` | string | Raw | `app` or `legacy_pos` (`app` preferred on identical cross-system duplicate pairs) |
| `status` | string | Raw | `DELIVERED`, `CANCELLED`, or `REFUNDED` |
| `gmv` | float | Raw | INR; negative exclusively on `REFUNDED` rows |
| `discount` | float | Raw | INR promo discount |
| `delivery_fee` | float | Raw | INR charged (`0.0` for `free_delivery` group post-launch) |
| `promo_code` | string | Raw | `SAVE15`, `NIGHT15`, or blank |
| `promised_minutes` | int | Raw | SLA target (`10` min) |
| `delivered_minutes` | float | Raw | Actual delivery time; blank/null preserved for non-delivered orders |
| `is_test` | bool | Raw | `True` for internal test records (excluded from delivered view) |
| `is_night_order` | bool | Derived | `0 <= order_hour_ist < 4` (`[00:00, 04:00)` IST) |
| `is_post_launch` | bool | Derived | `created_at_ist >= 2026-09-28T00:00:00+05:30` |
| `experiment_group` | string | Joined | `control` or `free_delivery` (blank for test orders) |
| `store_night_enabled` | bool | Joined | `True` for 16 night-enabled stores (4/city) |
| `net_revenue` | float | Derived | `0.22 * (gmv - discount) + delivery_fee` |
| `rider_cost` | float | Joined | Joined by `order_hour_ist` from `cost_rider_by_hour` |
| `packaging_cost` | float | Constant | `7.00` INR/order |
| `cm_pre_store_cost` | float | Derived | `net_revenue - rider_cost - packaging_cost` |

## 2. `store_night_unit_economics.csv`

Grain: **1 row per night-enabled `store_id` × operating `night_date_ist`** (`16 × 56 = 896` rows covering `2026-09-28` to `2026-11-22`). Includes `delivered_orders`, `is_zero_order_night`, `gmv`, `net_revenue`, `rider_cost`, `packaging_cost`, `night_store_cost` (`2300.00`), `allocated_store_cost_per_order`, and `contribution_margin`.

## 3. Supporting Dimension Tables

- `cleaned_customers.csv` (`42,000` rows): `customer_id`, `city`, `signup_date` (`2025-06-30` to `2026-08-03`).
- `cleaned_experiment_assignment.csv` (`42,000` rows): `customer_id`, `experiment_group` (`free_delivery`: `21,098`, `control`: `20,902`), `assigned_at` (`2026-09-28`).
- `cleaned_stores.csv` (`28` rows): `store_id`, `city`, `night_enabled` (`16` True, `12` False).
- `cleaned_riders.csv` (`240` rows): `rider_id`, `city`.
- `cleaned_cost_rider_by_hour.csv` (`24` rows): `hour` (`0–23`), `rider_cost_per_order`.

## 4. Phase 3 Relational Tables (`database/schema.sql`)

- `fact_orders` (`336,547` rows): Loaded from `cleaned_orders.csv`.
- `fact_refunds` (`10,005` rows): Normalized non-test refund ledger linking `refund_id` (`Oxxxxxxx-R`) → `parent_order_id` (`Oxxxxxxx`), storing positive `refunded_gmv = ABS(raw_gmv)`. **100% matched (`0` unmatched)** to `v_delivered_orders`.
- `fact_store_operating_costs` (`896` rows): Complete `16 night-enabled stores × 56 operating nights` spine (`2026-09-28` to `2026-11-22`), retaining zero-order nights so ₹2,300 fixed store cost is never dropped.
- `audit_phase2_metrics` (`8` rows): Exact pre-cleaning Phase 2 counts powering Q10 (`3,702` duplicate rows removed) and Q11 (`102,224` raw UTC rows).

