# METRIC_DEFINITIONS.md — Zippto Night Owl (Phase 3)

Strict, unambiguous business metric definitions preventing mix-ups between GMV, Net GMV, Gross Revenue, Net Revenue, and Contribution Margin.

| # | Metric | Business Meaning | Formula | Columns / Tables | Filters & Time Period | SQL Logic |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | **GMV** | Gross merchandise value of delivered items before discounts/refunds | `SUM(gmv)` | `v_delivered_orders.gmv` | `is_test=FALSE, status='DELIVERED'` | `SUM(gmv)` |
| 2 | **Net GMV** | GMV remaining after parent-linked refunds (`Q02`) | `SUM(gmv) - SUM(refunded_gmv)` | `v_delivered_with_refunds` | Post-launch `>= 2026-09-28 IST` | `SUM(gmv - refunded_gmv)` (also reports post-discount variant) |
| 3 | **Gross Revenue** | Platform goods commission (22%) + delivery fee before discounts | `SUM(0.22 * gmv + delivery_fee)` | `v_delivered_orders` | Delivered non-test | `0.22 * gmv + delivery_fee` |
| 4 | **Net Revenue** | Contractual cost-sheet platform revenue | `SUM(0.22 * (gmv - discount) + delivery_fee)` | `fact_orders.net_revenue` | Delivered non-test | `0.22 * (gmv - discount) + delivery_fee` |
| 5 | **Discounts** | Promo subsidies given on delivered orders (`SAVE15`, `NIGHT15`) | `SUM(discount)` | `v_delivered_orders.discount` | Delivered non-test | `SUM(discount)` |
| 6 | **Refunds** | Partial/full refund ledger rows (`Oxxxxxxx-R`) linked to parent orders | `SUM(ABS(raw_gmv))` | `fact_refunds.refunded_gmv` | Non-test; attributed by parent `order_date_ist` | `LEFT JOIN refund_agg ON order_id = parent_order_id` |
| 7 | **AOV** | Average gross merchandise value per delivered order | `SUM(gmv) / COUNT(orders)` | `v_delivered_orders` | Same window for numerator & denominator | `SUM(gmv) / COUNT(*)` |
| 8 | **Delivered Orders** | Completed non-test customer orders | `COUNT(*)` | `v_delivered_orders` | 16 weeks (`2026-08-03` to `2026-11-22`) for Q01 | `WHERE is_test=FALSE AND status='DELIVERED'` |
| 9 | **Night Orders** | Delivered orders placed in `[00:00:00, 04:00:00)` IST | `COUNT(*)` | `v_delivered_orders.is_night_order` | `0 <= order_hour_ist < 4` | `is_night_order = TRUE` |
| 10 | **Day Orders** | Delivered orders outside `[00:00, 04:00)` IST | `COUNT(*)` | `v_delivered_orders.is_night_order` | `order_hour_ist >= 4` | `is_night_order = FALSE` |
| 11 | **Refund Rate** | Percentage of delivered GMV refunded (parent-attributed) | `(Refunded GMV / GMV) × 100` | `v_delivered_with_refunds` | Post-launch | `100.0 * SUM(refunded_gmv) / SUM(gmv)` |
| 12 | **On-Time Delivery Rate** | Share of evaluated delivered orders arriving within promised SLA | `(On-time orders / Evaluated orders) × 100` | `delivered_minutes, promised_minutes` | Excludes NULL evaluation (0 missing in delivered) | `delivered_minutes <= promised_minutes` |
| 13 | **Contribution Margin** | Platform net revenue minus variable & fixed operating costs | `Net Rev - Rider - Packaging - Night Store Cost` | `v_store_night_economics` / `v_delivered_with_refunds` | Full 896-row store-night spine for night | Also shows `0.22 * refunded_gmv` margin-adjusted sensitivity |
| 14 | **Contribution Margin / Order** | Contribution margin divided by eligible delivered orders | `Total CM / Delivered Orders` | Same as CM | Consistent population | `Total CM / COUNT(*)` |
| 15 | **Night Repeat Rate** | Share of active night customers placing 2+ night orders | `(Cust >= 2 / Cust >= 1) × 100` | `customer_id` | Post-launch night delivered | `COUNT(DISTINCT customer_id)` |
| 16 | **Orders per Assigned User** | Eligible night orders per assigned user (incl. 0-order users) | `Group night orders / Group assigned users` | `fact_experiment_assignments LEFT JOIN` | Post-launch night delivered | `LEFT JOIN` keeps zero-order users |
| 17 | **Experiment Lift (%)** | Relative percentage difference (treatment vs control) | `((Treat - Ctrl) / Ctrl) × 100` | `Q12` | Post-launch night delivered (no p-value in Phase 3) | See `sql/business_questions.sql [Q12]` |
