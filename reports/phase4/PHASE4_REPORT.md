# PHASE4_REPORT.md — Zippto Night Owl Analytics & Experiment Findings

> **Runtime Note:** Executed using Python 3.11 stdlib exact math (`pandas`/`numpy`/`scipy`/`statsmodels`/`plotly` are not installed in this preview container). Reusable Plotly builders are saved in `dashboard/charts.py` for local Phase 5 execution.
> **Strategic Gate:** No final Continue/Modify/Stop recommendation is issued here (deferred to Phase 7).

## 1. Night vs Day Business Comparison (Post-Launch, 56 Complete Nights)

| Metric | Night (00:00–04:00 IST) | Day (04:00–24:00 IST) |
| --- | ---: | ---: |
| Delivered Orders | 29,343 | 144,383 |
| GMV | ₹13,940,154.26 | ₹83,063,651.18 |
| Net GMV (after refunds) | ₹13,561,155.98 | ₹81,559,868.43 |
| AOV | ₹475.08 | ₹575.30 |
| Refund Rate (parent-linked) | 2.72% | 1.81% |
| On-Time Delivery % | 80.31% | 66.58% |
| Contribution Margin (Total) | ₹-631,513.38 | ₹14,030,314.37 |
| Contribution Margin / Order | ₹-21.52 | ₹97.17 |
| Orders / Active Customer | 3.272 | 3.972 |

## 2. City Profitability (Night Post-Launch)

| City | Orders | Orders/Store-Night | Net Rev | Fixed Store Cost | Total CM | CM/Order | Repeat % | On-Time % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bengaluru | 10,070 | 44.96 | ₹1,151,934.20 | ₹515,200.00 | ₹-17,815.80 | ₹-1.77 | 85.95% | 80.26% |
| Mumbai | 8,973 | 40.06 | ₹1,014,023.24 | ₹515,200.00 | ₹-84,421.76 | ₹-9.41 | 85.96% | 80.73% |
| Hyderabad | 5,061 | 22.59 | ₹580,269.12 | ₹515,200.00 | ₹-263,895.88 | ₹-52.14 | 84.68% | 80.08% |
| Gurugram | 5,239 | 23.39 | ₹590,355.06 | ₹515,200.00 | ₹-265,379.94 | ₹-50.65 | 85.85% | 79.92% |

## 3. Night-Hour Profitability (Equal 25% Share of ₹2,300/Store-Night)

| Hour | Orders | GMV | Net Rev | Fixed Allocation | Total CM | CM/Order | On-Time % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 00:00–01:00 IST | 12,281 | ₹5,841,368.25 | ₹1,398,222.63 | ₹515,200.00 | ₹84,757.63 | ₹6.90 | 80.93% |
| 01:00–02:00 IST | 8,796 | ₹4,164,579.29 | ₹995,672.76 | ₹515,200.00 | ₹-91,267.24 | ₹-10.38 | 80.12% |
| 02:00–03:00 IST | 5,303 | ₹2,519,532.77 | ₹604,185.61 | ₹515,200.00 | ₹-255,709.39 | ₹-48.22 | 79.37% |
| 03:00–04:00 IST | 2,963 | ₹1,414,673.95 | ₹338,500.62 | ₹515,200.00 | ₹-369,294.38 | ₹-124.64 | 80.02% |

## 4. Free-Delivery Experiment (n=42,000 Assigned Users, Incl. Zero-Order Users)

- **SRM Check:** `20,902` control vs `21,098` treatment (`χ²=0.9147`, `p=0.3389` — Passed).
- **Pre-Treatment Balance:** Hist. orders SMD=`-0.0021`, Hist. GMV SMD=`-0.0061` (both `< 0.1` balanced).
- **Primary Outcome (Night Orders/User):** `0.7467` vs `0.6501` (`+14.85%`, 95% CI `[0.0670, 0.1262]`, Bootstrap 95% CI `[0.0681, 0.1243]`, `p=0.0`).
- **Pre-Store CM/User:** `₹27.82` vs `₹40.30` (`₹-12.48`, Bootstrap 95% CI `[-14.21, -10.79]`, `p=0.0`).
- **Novelty Check:** Early W1–W4 lift `+22.37%` vs Late W5–W8 lift `+7.46%` — **Temporary/fading novelty effect**.

## 5. Reconciliation vs Phase 3 SQL

| Metric | Phase 4 Python | Phase 3 SQL | Diff | Status |
| --- | ---: | ---: | ---: | --- |
| Night Delivered Orders | 29343 | 29343 | 0.0 | PASS |
| Night CM Total (INR) | -631513.38 | -631513.38 | 0.0 | PASS |
| Night CM / Order (INR) | -21.52 | -21.52 | 0.0 | PASS |
| Day CM Total (INR) | 14030314.37 | 14030314.37 | 0.0 | PASS |
| Day CM / Order (INR) | 97.17 | 97.17 | 0.0 | PASS |
| Night Repeat Rate (%) | 85.72 | 85.72 | 0.0 | PASS |
| Exp Control Orders/User | 0.6501 | 0.6501 | 0.0 | PASS |
| Exp Treatment Orders/User | 0.7467 | 0.7467 | 0.0 | PASS |
