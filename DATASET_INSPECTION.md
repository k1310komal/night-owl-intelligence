# DATASET_INSPECTION.md — Zippto Night Owl (Phase 1 Completed)

> **Status: COMPLETED — All 7 source files inspected read-only.**
> Source directory: `public/assets/aistudio/` (unmodified).

## 1. Dataset Inventory

| File Name | Format | Size | Rows | Columns | Primary Key / Grain |
| --- | --- | ---: | ---: | ---: | --- |
| `orders_edc4f4fe.csv` | CSV | 36.92 MB | 340,249 | 15 | `order_id` (336,547 unique) |
| `customers_27f8a912.csv` | CSV | 1.17 MB | 42,000 | 3 | `customer_id` |
| `experiment_assignment_93f293de.csv` | CSV | 1.26 MB | 42,000 | 3 | `customer_id` (1:1 with customers) |
| `riders_08f1467a.csv` | CSV | 4.0 KB | 240 | 2 | `rider_id` (60 per city) |
| `stores_1cb78671.csv` | CSV | 628 B | 28 | 3 | `store_id` (7/city; 4/city night-enabled = 16 total) |
| `cost_rider_by_hour_4f8ba651.csv` | CSV | 208 B | 24 | 2 | `hour` (0–23 IST) |
| `cost_sheet_fc6edd85.json` | JSON | 324 B | — | 4 | Business margin & cost constants |

> Note: `questions.md` was not included in the uploaded files.

## 2. Verified Key Findings & Data-Quality Risks

1. **Duplicate Rows & Cross-System Pairs**
   - `1,133` exact full-row duplicates.
   - `2,569` duplicate `order_id` pairs differing only by city alias (`Bangalore`/`Bengaluru`), timestamp timezone representation (`legacy_pos` UTC `Z` vs `app` naive IST), or both.
   - Once canonicalized, **0 unresolved conflicting order IDs** remain.
2. **Timestamp Formats (Verified Exact)**
   - `legacy_pos` (`102,224` raw rows): UTC ISO-8601 (`Z` suffix).
   - `app` (`238,025` raw rows): IST (`Asia/Kolkata`) local time stored without offset.
   - Proof: `1,547` cross-system duplicate pairs match down to the exact second once `legacy_pos` is shifted `+05:30`.
3. **City Name Variants (13 raw → 4 canonical)**
   - `Bengaluru`, `bengaluru `, `Bangalore`, `BLR` → `Bengaluru`
   - `Mumbai`, `mumbai`, `Bombay` → `Mumbai`
   - `Gurugram`, `gurugram`, `Gurgaon` → `Gurugram`
   - `Hyderabad`, `hyderabad `, `Hyd` → `Hyderabad`
4. **Test Orders & Referential Integrity**
   - All `917` raw orphan `customer_id` references (`900` unique orders) belong exclusively to `is_test = True`.
   - `0` non-test orphan customers, `0` orphan stores, `0` orphan riders, `100%` 1:1 experiment coverage.
5. **Refunded Negative GMV**
   - All `10,128` raw negative GMV rows (`10,005` unique non-test orders) correspond 1:1 with `status = 'REFUNDED'`.
6. **Operating Window & Spillover Date**
   - Complete operating dates: `2026-08-03` through `2026-11-22`.
   - Post-launch Night Owl window: `2026-09-28` through `2026-11-22` = **56 complete nights (8 full weeks)**.
   - `2026-11-23` contains only `36` spillover `REFUNDED` rows (0 delivered or cancelled orders) up to `05:03:47 IST`; excluded from the fixed store-night cost spine so phantom zero-order costs are not accrued.

## 3. Confirmed Business Rules (From `cost_sheet_fc6edd85.json`)

- **Night Orders Window:** `[00:00:00, 04:00:00)` IST (midnight inclusive, 04:00 exclusive).
- **Launch Timestamp:** `2026-09-28 00:00:00+05:30`.
- **Net Revenue Formula:** `0.22 * (GMV - discount) + delivery_fee`.
- **Packaging Cost:** `₹7.00 / order`.
- **Rider Cost by IST Hour:** `₹58` (`00–03`), `₹42` (`04–05, 22–23`), `₹34` (`06–21`).
- **Fixed Night Store Cost:** `₹2,300.00 / night-enabled store / night` across all `16` night-enabled stores since launch.
