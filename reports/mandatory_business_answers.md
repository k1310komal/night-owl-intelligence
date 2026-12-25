# Mandatory Business Answers — Zippto Night Owl (Phase 3)

> Executed live against relational SQL mirror (`database/zippto_mirror.sqlite`) loaded from Phase 2 processed CSVs. DuckDB DDL (`database/schema.sql`) and Python module (`src/database.py`) match identically for local `zippto.duckdb` execution.

| Question | Business Question | Numerical Answer | SQL Query | Interpretation |
| --- | --- | --- | --- | --- |
| Q01 | Total delivered orders (16 weeks) | 316,981 delivered orders | `sql/business_questions.sql [Q01]` | Raw 340,249 -> Unique 336,547 -> Non-test 335,647 -> Delivered 316,981 (2026-08-03 to 2026-11-22). |
| Q02 | Net GMV by city since launch | Bengaluru: ₹32,123,771.74; Mumbai: ₹29,164,027.49; Gurugram: ₹17,017,372.66; Hyderabad: ₹16,815,852.52 | `sql/business_questions.sql [Q02]` | Ranked highest to lowest using gross GMV minus parent-linked refunded GMV since 2026-09-28 IST. |
| Q03 | Night order share since launch | 16.89% | `sql/business_questions.sql [Q03]` | 29,343 night / 173,726 total delivered orders since launch. |
| Q04 | AOV and GMV: Night vs Day | Night AOV ₹475.08 (GMV ₹13,940,154.26, n=29,343) vs Day AOV ₹575.30 (GMV ₹83,063,651.18, n=144,383) | `sql/business_questions.sql [Q04]` | Post-launch delivered orders; AOV = SUM(GMV) / COUNT(delivered orders). |
| Q05 | On-time delivery % (Night vs Day) | Night 80.31% (23,566/29,343) vs Day 66.58% (96,136/144,383) | `sql/business_questions.sql [Q05]` | delivered_minutes <= promised_minutes; 0 missing evaluations among delivered orders. |
| Q06 | Contribution margin per order (Night vs Day) | Night ₹-21.52/order (total ₹-631,513.38) vs Day ₹97.17/order (total ₹14,030,314.37) | `sql/business_questions.sql [Q06]` | Cost-sheet basis incl. ₹2,060,800.00 fixed store cost (896 store-nights, 0 zero-order nights). Refund-margin-adjusted Night CM/order: ₹-24.36. |
| Q07 | City with most negative night margin | Hyderabad: ₹-52.14/order (total ₹-263,895.88) | `sql/business_questions.sql [Q07]` | 5,061 orders, Net Rev ₹580,269.12, Rider ₹293,538.00, Pkg ₹35,427.00, Store ₹515,200.00. |
| Q08 | Night repeat rate since launch | 85.72% | `sql/business_questions.sql [Q08]` | 7,687 distinct customers with 2+ orders / 8,968 with 1+ night orders. |
| Q09 | Refund rate: Night vs Day | Night 2.72% (₹378,998.28 / ₹13,940,154.26) vs Day 1.81% (₹1,503,782.75 / ₹83,063,651.18) | `sql/business_questions.sql [Q09]` | Parent-order linked (Oxxxxxxx-R -> Oxxxxxxx) to avoid refund-timestamp window misattribution. |
| Q10 | Duplicate order rows removed | 3,702 rows (1,133 exact + 2,569 alias/TZ) | `sql/business_questions.sql [Q10]` | Retrieved from Phase 2 audit table (raw 340,249 -> unique 336,547). |
| Q11 | Raw rows with UTC timestamps | 102,224 rows (30.04%) | `sql/business_questions.sql [Q11]` | Retrieved from Phase 2 timestamp audit (all legacy_pos UTC 'Z' rows; app rows: 238,025). |
| Q12 | Free-delivery experiment (night orders/user) | Treatment 0.7467 vs Control 0.6501 (+14.85% lift) | `sql/business_questions.sql [Q12]` | Assigned users incl. zero-order users: free_delivery n=21,098 (15,754 orders), control n=20,902 (13,589 orders). Statistical significance deferred to Phase 4. |
