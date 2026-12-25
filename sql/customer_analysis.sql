-- Customer Behavior & Repeat Order Analysis (IST, distinct customer IDs)

-- City-level Night Repeat Rate (Post-Launch)
WITH cust_city_night AS (
    SELECT
        city,
        customer_id,
        COUNT(*) AS night_orders
    FROM v_delivered_with_refunds
    WHERE is_post_launch = TRUE
      AND is_night_order = TRUE
    GROUP BY city, customer_id
)
SELECT
    city,
    COUNT(*) AS active_night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    SUM(CASE WHEN night_orders >= 3 THEN 1 ELSE 0 END) AS loyal_3plus_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_pct
FROM cust_city_night
GROUP BY city
ORDER BY repeat_rate_pct DESC;

-- Order Frequency Distribution (Night Window Post-Launch)
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM v_delivered_with_refunds
    WHERE is_post_launch = TRUE AND is_night_order = TRUE
    GROUP BY customer_id
)
SELECT
    CASE WHEN night_orders >= 5 THEN '5+' ELSE CAST(night_orders AS VARCHAR) END AS orders_bucket,
    COUNT(*) AS customers
FROM cust_night
GROUP BY 1
ORDER BY 1;
