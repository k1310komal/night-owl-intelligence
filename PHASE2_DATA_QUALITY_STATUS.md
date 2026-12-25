# PHASE2_DATA_QUALITY_STATUS.md — Zippto Night Owl

> **Execution Status: COMPLETED ON REAL DATA**
> Executed cleanly using `scripts/run_real_analytics.py` (Python 3.11 stdlib) against all 7 unmodified source files in `public/assets/aistudio/`.

## 1. Execution Summary

| Metric | Value |
| --- | ---: |
| Raw `orders` rows | 340,249 |
| Exact full-row duplicates removed | 1,133 |
| Alias/timezone duplicate pairs resolved | 2,569 |
| Unresolved conflicting `order_id`s | 0 |
| Canonical unique orders (`cleaned_orders.csv`) | 336,547 |
| Unique test orders excluded (`is_test = True`) | 900 |
| Non-test `REFUNDED` orders (negative GMV) | 10,005 |
| Non-test `CANCELLED` orders | 8,661 |
| Non-test `DELIVERED` orders (`cleaned_delivered_orders.csv`) | 316,981 |
| City values standardized (`13` raw → `4` canonical) | 102,359 rows normalized |
| UTC (`legacy_pos`) timestamps shifted to IST | 102,224 raw rows |
| Invalid / missing timestamps | 0 |
| Non-test orphan foreign keys (customer/store/rider) | 0 |

## 2. Generated Artifacts

- `data/processed/cleaned_orders.csv` — Master canonical table (`336,547` rows)
- `data/processed/cleaned_delivered_orders.csv` — Analysis-ready delivered orders (`316,981` rows)
- `data/processed/store_night_unit_economics.csv` — Full `16 × 56 = 896` store-night cost spine
- `data/processed/cleaned_customers.csv`, `cleaned_stores.csv`, `cleaned_riders.csv`, `cleaned_experiment_assignment.csv`, `cleaned_cost_rider_by_hour.csv`
- `reports/raw_inspection_profile.json` & `reports/verified_schema.json`
- `reports/artifacts/DATA_QUALITY_REPORT.md` & `DATA_QUALITY_REPORT.json`
- `reports/artifacts/ANALYTICS_SUMMARY.json`

## 3. Unit Tests & Verification

- Existing modular pipeline (`src/run_phase2_pipeline.py` + `src/*.py`) remains intact with `15/15` passing unit tests.
- Real-data execution verified `0` unresolved conflicts, `0` non-test orphans, and exact operating spine alignment (`2026-09-28` to `2026-11-22`, excluding `36` spillover refund rows on `2026-11-23`).
