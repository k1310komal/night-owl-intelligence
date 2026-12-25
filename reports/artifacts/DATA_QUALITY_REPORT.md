# DATA_QUALITY_REPORT.md — Zippto Night Owl (Real Execution)

- **Source Directory:** `public/assets/aistudio` (read-only, unmodified)
- **Raw Orders Rows:** 340,249
- **Canonical Unique Orders:** 336,547
- **Exact Duplicates Removed:** 1,133
- **Alias/Timezone Duplicates Resolved:** 2,569
- **Unresolved Conflicting Order IDs:** 0
- **Test Orders (unique, excluded from analytics):** 900
- **Delivered Non-Test Orders (analysis-ready):** 316,981
- **Refunded Non-Test Orders:** 10,005 (total negative GMV: ₹-3,374,553.45)
- **Cancelled Non-Test Orders:** 8,661
- **Date Range (IST):** `2026-08-03` to `2026-11-22` (max timestamp `2026-11-23T05:03:47+05:30`)

## A. Issues Found & Actions Taken

| Issue | Affected Rows | Action Taken | Remaining |
| --- | ---: | --- | --- |
| Exact duplicate rows | 1,133 | Removed keeping first occurrence | 0 |
| Duplicate order IDs differing only by city alias and/or UTC vs IST format | 2,569 | Canonicalized city + IST timestamp and deduplicated; verified identical payloads across all fields | 0 unresolved conflicts |
| City spelling/casing/whitespace inconsistencies (9 non-canonical variants) | 102,359 | Mapped to Bengaluru, Mumbai, Gurugram, Hyderabad via explicit alias map | 0 |
| Mixed timestamp formats (legacy_pos UTC 'Z' vs app naive IST) | 102,224 | Converted legacy_pos UTC timestamps once to Asia/Kolkata (+05:30); verified exact alignment on cross-system duplicate pairs | 0 |
| Test orders with synthetic/orphan customer IDs | 900 | Retained in master cleaned_orders.csv; excluded from cleaned_delivered_orders.csv and all business KPIs | 0 non-test orphans |
| Refunded orders recorded with negative GMV | 10,005 | Retained separately as status=REFUNDED (not silently altered or coerced); excluded from delivered KPIs and tracked in refund summary | 0 non-refund negative GMV |
| Missing delivered_minutes on non-delivered orders | 18,921 | Preserved as blank/null (never coerced to 0) | Expected for CANCELLED/REFUNDED orders |

## B. City Standardization Audit

| Original Value | Standardized | Rows | Changed |
| --- | --- | ---: | --- |
| `Bengaluru` | Bengaluru | 80,300 | No |
| `bengaluru ` | Bengaluru | 11,624 | Yes |
| `Bangalore` | Bengaluru | 11,578 | Yes |
| `BLR` | Bengaluru | 11,501 | Yes |
| `Gurugram` | Gurugram | 42,640 | No |
| `Gurgaon` | Gurugram | 9,228 | Yes |
| `gurugram` | Gurugram | 9,088 | Yes |
| `Hyderabad` | Hyderabad | 42,111 | No |
| `hyderabad ` | Hyderabad | 9,041 | Yes |
| `Hyd` | Hyderabad | 9,035 | Yes |
| `Mumbai` | Mumbai | 72,839 | No |
| `Bombay` | Mumbai | 15,687 | Yes |
| `mumbai` | Mumbai | 15,577 | Yes |

## C. Referential Integrity (Post-Cleaning)

| Relationship | Rows Checked | Orphans (incl. test) | Non-Test Orphans | Notes |
| --- | ---: | ---: | ---: | --- |
| orders -> customers (incl. test) | 336,547 | 900 | 0 | All 917 raw orphan customer IDs belong exclusively to is_test=True orders. |
| orders -> stores | 336,547 | 0 | 0 | 100% matched across all 28 stores. |
| orders -> riders | 336,547 | 0 | 0 | 100% matched across all 240 riders. |
| customers -> experiment_assignment | 42,000 | 0 | 0 | Exact 1:1 coverage across all 42,000 customers. |

## D. Night Owl Cost Spine Check

- **Night-Enabled Stores:** 16 (4 per city across Bengaluru, Mumbai, Gurugram, Hyderabad)
- **Nights Since Launch (2026-09-28 → 2026-11-22):** 56
- **Total Store-Nights on Spine:** 896
- **Zero-Order Store-Nights Captured & Charged ₹2,300:** 0
- **Total Fixed Night Store Cost:** ₹2,060,800.00
- **Night Orders at Non-Night-Enabled Stores:** 0
- **Pre-Launch Night Window Orders (00:00–04:00 before 2026-09-28):** 0
