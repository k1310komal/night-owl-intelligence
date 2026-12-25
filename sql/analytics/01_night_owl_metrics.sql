-- Zippto Night Owl — Reusable Business Analytics SQL Queries (DuckDB)
-- Single source of truth for dashboard, reports, and future read-only SQL Q&A.

-- Q1: Overall Night Owl Unit Economics (Post-Launch 00:00-04:00 IST, full store spine)
SELECT
    COUNT(*) AS store_nights,
    SUM(CASE WHEN is_zero_order_night THEN 1 ELSE 0 END) AS zero_order_nights,
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(gmv), 2) AS gmv,
    ROUND(SUM(discount), 2) AS discount,
    ROUND(SUM(delivery_fee), 2) AS delivery_fee,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(rider_cost), 2) AS rider_cost,
    ROUND(SUM(packaging_cost), 2) AS packaging_cost,
    ROUND(SUM(night_store_cost_inr), 2) AS store_night_cost,
    ROUND(SUM(contribution_margin), 2) AS contribution_margin,
    ROUND(SUM(contribution_margin) / NULLIF(SUM(delivered_orders), 0), 2) AS cm_per_order
FROM v_store_night_unit_economics;

-- Q2: City-Level Night Owl Profitability & Breakeven Gap
SELECT
    city,
    COUNT(DISTINCT store_id) AS night_enabled_stores,
    COUNT(*) AS store_nights,
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(delivered_orders) * 1.0 / COUNT(*), 2) AS orders_per_store_night,
    ROUND(SUM(gmv), 2) AS gmv,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(contribution_margin), 2) AS contribution_margin,
    ROUND(SUM(contribution_margin) / NULLIF(SUM(delivered_orders), 0), 2) AS cm_per_order
FROM v_store_night_unit_economics
GROUP BY city
ORDER BY contribution_margin DESC;

-- Q3: Store-Level Night Contribution Margin Ranking
SELECT
    store_id,
    city,
    COUNT(*) AS nights_active,
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(delivered_orders) * 1.0 / COUNT(*), 2) AS orders_per_night,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(rider_cost + packaging_cost), 2) AS variable_costs,
    ROUND(SUM(night_store_cost_inr), 2) AS fixed_store_cost,
    ROUND(SUM(contribution_margin), 2) AS contribution_margin,
    ROUND(SUM(contribution_margin) / NULLIF(SUM(delivered_orders), 0), 2) AS cm_per_order
FROM v_store_night_unit_economics
GROUP BY store_id, city
ORDER BY contribution_margin DESC;

-- Q4: Hourly Demand, Rider Rate & SLA Performance (Post-Launch)
SELECT
    order_hour_ist,
    is_night_order,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gmv,
    ROUND(AVG(rider_cost), 2) AS rider_cost_rate,
    ROUND(AVG(cm_pre_store_cost), 2) AS cm_pre_store_per_order,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes > promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS sla_breach_pct
FROM orders_delivered
WHERE is_post_launch = true
GROUP BY order_hour_ist, is_night_order
ORDER BY order_hour_ist;

-- Q5: Free Delivery A/B Experiment Summary (Night Window Post-Launch)
WITH per_customer AS (
    SELECT
        e.experiment_group,
        e.customer_id,
        COUNT(o.order_id) AS orders,
        COALESCE(SUM(o.gmv), 0.0) AS gmv,
        COALESCE(SUM(o.net_revenue), 0.0) AS net_revenue,
        COALESCE(SUM(o.cm_pre_store_cost), 0.0) AS cm_pre_store
    FROM experiment_assignment e
    LEFT JOIN orders_delivered o
      ON e.customer_id = o.customer_id
     AND o.is_post_launch = true
     AND o.is_night_order = true
    GROUP BY e.experiment_group, e.customer_id
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_customers,
    SUM(CASE WHEN orders > 0 THEN 1 ELSE 0 END) AS ordered_customers,
    ROUND(100.0 * AVG(CASE WHEN orders > 0 THEN 1.0 ELSE 0.0 END), 2) AS conversion_pct,
    ROUND(100.0 * AVG(CASE WHEN orders >= 2 THEN 1.0 ELSE 0.0 END), 2) AS repeat_pct,
    ROUND(AVG(orders), 4) AS orders_per_customer,
    ROUND(AVG(gmv), 2) AS gmv_per_customer,
    ROUND(AVG(net_revenue), 2) AS net_rev_per_customer,
    ROUND(AVG(cm_pre_store), 2) AS cm_pre_store_per_customer
FROM per_customer
GROUP BY experiment_group
ORDER BY experiment_group;

-- Q6: Promo Code Profitability (Post-Launch Delivered)
SELECT
    COALESCE(NULLIF(promo_code, ''), 'No Promo') AS promo_code,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_orders,
    ROUND(SUM(gmv), 2) AS gmv,
    ROUND(SUM(discount), 2) AS total_discount,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(cm_pre_store_cost), 2) AS avg_cm_pre_store
FROM orders_delivered
WHERE is_post_launch = true
GROUP BY 1
ORDER BY orders DESC;
