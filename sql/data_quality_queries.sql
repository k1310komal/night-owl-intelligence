-- Phase 3 Database Integrity & Reconciliation Assertions
-- Every check must return failed_rows = 0.

SELECT 'pk_unique_fact_orders' AS check_name, COUNT(*) - COUNT(DISTINCT order_id) AS failed_rows FROM fact_orders
UNION ALL
SELECT 'pk_unique_dim_customers', COUNT(*) - COUNT(DISTINCT customer_id) FROM dim_customers
UNION ALL
SELECT 'pk_unique_dim_stores', COUNT(*) - COUNT(DISTINCT store_id) FROM dim_stores
UNION ALL
SELECT 'pk_unique_dim_riders', COUNT(*) - COUNT(DISTINCT rider_id) FROM dim_riders
UNION ALL
SELECT 'pk_unique_assignments', COUNT(*) - COUNT(DISTINCT customer_id) FROM fact_experiment_assignments
UNION ALL
SELECT 'non_test_orphan_customer', COUNT(*)
FROM fact_orders o LEFT JOIN dim_customers c ON o.customer_id = c.customer_id
WHERE o.is_test = FALSE AND c.customer_id IS NULL
UNION ALL
SELECT 'orphan_store', COUNT(*)
FROM fact_orders o LEFT JOIN dim_stores s ON o.store_id = s.store_id
WHERE s.store_id IS NULL
UNION ALL
SELECT 'orphan_rider', COUNT(*)
FROM fact_orders o LEFT JOIN dim_riders r ON o.rider_id = r.rider_id
WHERE r.rider_id IS NULL
UNION ALL
SELECT 'unmatched_refund_parent', COUNT(*)
FROM fact_refunds r LEFT JOIN v_delivered_orders o ON r.parent_order_id = o.order_id
WHERE o.order_id IS NULL
UNION ALL
SELECT 'unexpected_city_value', COUNT(*)
FROM fact_orders
WHERE city NOT IN ('Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad')
UNION ALL
SELECT 'store_night_spine_completeness',
       ABS(COUNT(*) - ((SELECT COUNT(*) FROM dim_stores WHERE night_enabled = TRUE) * 56))
FROM fact_store_operating_costs;
