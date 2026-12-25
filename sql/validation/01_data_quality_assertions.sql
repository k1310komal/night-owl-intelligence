-- Zippto Night Owl — Data Quality SQL Assertions (DuckDB)
-- Every check returns failed_rows = 0 when the cleaned layer satisfies invariants.

-- 1. Unique primary key in master orders
SELECT 'duplicate_order_id_in_master' AS check_name,
       COUNT(*) - COUNT(DISTINCT order_id) AS failed_rows
FROM orders_master;

-- 2. Zero test orders or non-delivered statuses in analysis-ready table
SELECT 'non_delivered_or_test_in_delivered_view' AS check_name,
       COUNT(*) AS failed_rows
FROM orders_delivered
WHERE is_test = true OR status <> 'DELIVERED';

-- 3. City standardization completeness (strictly 4 canonical cities)
SELECT 'unexpected_city_value' AS check_name,
       COUNT(*) AS failed_rows
FROM orders_master
WHERE city NOT IN ('Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad');

-- 4. Referential integrity: non-test orders -> customers
SELECT 'non_test_orphan_customer' AS check_name,
       COUNT(*) AS failed_rows
FROM orders_master o
LEFT JOIN dim_customers c ON o.customer_id = c.customer_id
WHERE o.is_test = false AND c.customer_id IS NULL;

-- 5. Referential integrity: orders -> stores
SELECT 'orphan_store' AS check_name,
       COUNT(*) AS failed_rows
FROM orders_master o
LEFT JOIN dim_stores s ON o.store_id = s.store_id
WHERE s.store_id IS NULL;

-- 6. Referential integrity: orders -> riders
SELECT 'orphan_rider' AS check_name,
       COUNT(*) AS failed_rows
FROM orders_master o
LEFT JOIN dim_riders r ON o.rider_id = r.rider_id
WHERE r.rider_id IS NULL;

-- 7. Store-night spine completeness (16 night-enabled stores × 56 operating nights = 896)
SELECT 'store_night_spine_row_count_mismatch' AS check_name,
       ABS(COUNT(*) - (
           (SELECT COUNT(*) FROM dim_stores WHERE night_enabled = true)
           * (SELECT COUNT(*) FROM v_operating_night_dates)
       )) AS failed_rows
FROM v_store_night_unit_economics;
