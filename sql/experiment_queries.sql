-- Experiment Integrity & Subgroup Breakdowns (No significance claims — deferred to Phase 4)

-- Assignment Uniqueness & City Balance Check
SELECT
    c.city,
    e.experiment_group,
    COUNT(*) AS assigned_users
FROM fact_experiment_assignments e
INNER JOIN dim_customers c
  ON e.customer_id = c.customer_id
GROUP BY c.city, e.experiment_group
ORDER BY c.city, e.experiment_group;

-- Delivery-fee Compliance Check (Post-Launch Night Delivered Orders)
SELECT
    experiment_group,
    delivery_fee,
    COUNT(*) AS delivered_night_orders
FROM v_delivered_with_refunds
WHERE is_post_launch = TRUE
  AND is_night_order = TRUE
GROUP BY experiment_group, delivery_fee
ORDER BY experiment_group, delivery_fee;

-- Unassigned Order Check (Must equal 0 non-test orders)
SELECT COUNT(*) AS unassigned_non_test_post_launch_night_orders
FROM v_delivered_with_refunds o
LEFT JOIN fact_experiment_assignments e
  ON o.customer_id = e.customer_id
WHERE o.is_post_launch = TRUE
  AND o.is_night_order = TRUE
  AND e.customer_id IS NULL;
