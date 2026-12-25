# BUSINESS_QUESTION_MAPPING.md — Zippto Night Owl (Phase 3: All 12 Mandatory Questions)

All answers below come directly from executed SQL (`sql/business_questions.sql`) saved in `reports/mandatory_business_answers.csv` and `reports/sql_query_results/`. See `SQL_RESULTS_VALIDATION.md` for independent cross-checks.

| ID | Mandatory Question | Executed SQL Answer | Table / View |
| --- | --- | --- | --- |
| Q01 | Total delivered orders (16 weeks) | **316,981** (Raw `340,249` → Unique `336,547` → Non-test `335,647` → Delivered `316,981`) | `fact_orders`, `audit_phase2_metrics` |
| Q02 | Net GMV by city since launch | Bengaluru `₹32,123,771.74` · Mumbai `₹29,164,027.49` · Gurugram `₹17,017,372.66` · Hyderabad `₹16,815,852.52` | `v_delivered_with_refunds` |
| Q03 | Night order share since launch | **16.89%** (`29,343` / `173,726`) | `v_delivered_with_refunds` |
| Q04 | AOV & GMV: Night vs Day | Night **₹475.08** (`₹13,940,154.26`, n=`29,343`) vs Day **₹575.30** (`₹83,063,651.18`, n=`144,383`) | `v_delivered_with_refunds` |
| Q05 | On-time delivery % (Night vs Day) | Night **80.31%** (`23,566`/`29,343`) vs Day **66.58%** (`96,136`/`144,383`) | `v_delivered_with_refunds` |
| Q06 | Contribution margin/order (Night vs Day) | Night **₹-21.52/order** (`₹-631,513.38` incl. `₹2,060,800` fixed store cost) vs Day **₹97.17/order** (`₹14,030,314.37`) | `v_store_night_economics`, `v_delivered_with_refunds` |
| Q07 | City with most negative night margin | **Hyderabad** (`₹-52.14/order`, total `₹-263,895.88`) | `v_store_night_economics` |
| Q08 | Night repeat rate since launch | **85.72%** (`customers >= 2` / `customers >= 1`) | `v_delivered_with_refunds` |
| Q09 | Refund rate: Night vs Day (parent-linked) | Night **2.72%** (`₹378,998.28` / `₹13,940,154.26`) vs Day **1.81%** (`₹1,503,782.75` / `₹83,063,651.18`) | `v_delivered_with_refunds`, `fact_refunds` |
| Q10 | Duplicate order rows removed | **3,702** (`1,133` exact + `2,569` alias/TZ) | `audit_phase2_metrics` |
| Q11 | Raw rows with UTC timestamps | **102,224** (`30.04%` of raw rows; all `legacy_pos`) | `audit_phase2_metrics` |
| Q12 | Free-delivery experiment (orders/assigned user) | Treatment **0.7467** vs Control **0.6501** (**+14.85% lift**; no significance claim in Phase 3) | `fact_experiment_assignments`, `v_delivered_with_refunds` |
