-- =============================================================================
-- Zippto Night Owl — Phase 3 Mandatory Business Questions (Q1–Q12)
-- Each query is tagged with -- [Qxx] for automated execution & validation.
-- All timestamps use standardized IST (Asia/Kolkata).
-- Night window: [00:00:00, 04:00:00) IST; Launch: 2026-09-28 00:00:00+05:30.
-- =============================================================================

-- [Q01] Total delivered orders across all 16 weeks (with raw→delivered reconciliation)
SELECT
    (SELECT metric_value FROM audit_phase2_metrics WHERE metric_key = 'raw_order_rows') AS raw_order_rows,
    (SELECT COUNT(DISTINCT order_id) FROM fact_orders) AS unique_orders,
    (SELECT COUNT(*) FROM fact_orders WHERE is_test = FALSE) AS non_test_cleaned_orders,
    SUM(CASE WHEN is_test = FALSE AND status = 'DELIVERED' THEN 1 ELSE 0 END) AS delivered_orders,
    SUM(CASE WHEN is_test = FALSE AND status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_orders,
    SUM(CASE WHEN is_test = FALSE AND status = 'REFUNDED' THEN 1 ELSE 0 END) AS refunded_ledger_rows,
    SUM(CASE WHEN is_test = TRUE THEN 1 ELSE 0 END) AS test_orders_excluded,
    MIN(CASE WHEN is_test = FALSE AND status = 'DELIVERED' THEN order_date_ist END) AS min_delivered_date,
    MAX(CASE WHEN is_test = FALSE AND status = 'DELIVERED' THEN order_date_ist END) AS max_delivered_date
FROM fact_orders;

-- [Q02] Net GMV by city since launch (ranked highest to lowest)
SELECT
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(discount), 2) AS total_discounts,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv,
    ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv_after_refunds,
    ROUND(SUM(gmv - discount - refunded_gmv), 2) AS net_gmv_after_discounts_and_refunds,
    ROUND(SUM(net_revenue_cost_sheet), 2) AS net_revenue_cost_sheet
FROM v_delivered_with_refunds
WHERE is_post_launch = TRUE
GROUP BY city
ORDER BY net_gmv_after_refunds DESC;

-- [Q03] Night order share since launch (same population & period)
SELECT
    SUM(CASE WHEN is_night_order = TRUE THEN 1 ELSE 0 END) AS night_delivered_orders,
    SUM(CASE WHEN is_night_order = FALSE THEN 1 ELSE 0 END) AS day_delivered_orders,
    COUNT(*) AS total_delivered_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night_order = TRUE THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM v_delivered_with_refunds
WHERE is_post_launch = TRUE;

-- [Q04] AOV and GMV: Night vs Day since launch
SELECT
    CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(SUM(gmv) / COUNT(*), 2) AS aov,
    ROUND(SUM(discount), 2) AS total_discounts,
    ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv_after_refunds
FROM v_delivered_with_refunds
WHERE is_post_launch = TRUE
GROUP BY CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END
ORDER BY daypart DESC;

-- [Q05] On-time delivery percentage: Night vs Day since launch
SELECT
    CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    COUNT(*) AS total_delivered_orders,
    SUM(CASE WHEN is_on_time IS NOT NULL THEN 1 ELSE 0 END) AS eligible_orders_with_eval,
    SUM(CASE WHEN is_on_time IS NULL THEN 1 ELSE 0 END) AS missing_delivery_eval,
    SUM(CASE WHEN is_on_time = 1 THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * SUM(CASE WHEN is_on_time = 1 THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN is_on_time IS NOT NULL THEN 1 ELSE 0 END), 0), 2) AS on_time_pct
FROM v_delivered_with_refunds
WHERE is_post_launch = TRUE
GROUP BY CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END
ORDER BY daypart DESC;

-- [Q06] Contribution margin per order: Night vs Day since launch (includes complete store-night cost spine)
WITH night_spine AS (
    SELECT
        SUM(night_store_cost_inr) AS total_night_store_cost,
        COUNT(*) AS store_nights,
        SUM(CASE WHEN delivered_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM v_store_night_economics
),
seg AS (
    SELECT
        is_night_order,
        COUNT(*) AS delivered_orders,
        SUM(gmv) AS gmv,
        SUM(discount) AS discounts,
        SUM(delivery_fee) AS delivery_fees,
        SUM(refunded_gmv) AS refunded_gmv,
        SUM(net_revenue_cost_sheet) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM v_delivered_with_refunds
    WHERE is_post_launch = TRUE
    GROUP BY is_night_order
)
SELECT
    CASE WHEN s.is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    s.delivered_orders,
    ROUND(s.gmv, 2) AS gmv,
    ROUND(s.discounts, 2) AS discounts,
    ROUND(s.delivery_fees, 2) AS delivery_fees,
    ROUND(s.refunded_gmv, 2) AS refunded_gmv,
    ROUND(s.net_revenue, 2) AS net_revenue_cost_sheet,
    ROUND(s.rider_cost, 2) AS rider_cost,
    ROUND(s.packaging_cost, 2) AS packaging_cost,
    ROUND(CASE WHEN s.is_night_order = TRUE THEN ns.total_night_store_cost ELSE 0.0 END, 2) AS store_operating_cost,
    CASE WHEN s.is_night_order = TRUE THEN ns.store_nights ELSE 0 END AS store_nights_on_spine,
    CASE WHEN s.is_night_order = TRUE THEN ns.zero_order_store_nights ELSE 0 END AS zero_order_store_nights,
    ROUND(s.net_revenue - s.rider_cost - s.packaging_cost
          - CASE WHEN s.is_night_order = TRUE THEN ns.total_night_store_cost ELSE 0.0 END, 2) AS total_cm_cost_sheet,
    ROUND((s.net_revenue - s.rider_cost - s.packaging_cost
          - CASE WHEN s.is_night_order = TRUE THEN ns.total_night_store_cost ELSE 0.0 END) / s.delivered_orders, 2) AS cm_per_order_cost_sheet,
    ROUND((s.net_revenue - (0.22 * s.refunded_gmv) - s.rider_cost - s.packaging_cost
          - CASE WHEN s.is_night_order = TRUE THEN ns.total_night_store_cost ELSE 0.0 END) / s.delivered_orders, 2) AS cm_per_order_refund_margin_adj
FROM seg s
CROSS JOIN night_spine ns
ORDER BY daypart DESC;

-- [Q07] City with the most negative night margin (ranked lowest to highest)
SELECT
    city,
    COUNT(*) AS store_nights,
    SUM(CASE WHEN is_zero_order_night = TRUE THEN 1 ELSE 0 END) AS zero_order_nights,
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(gmv), 2) AS gmv,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(rider_cost), 2) AS rider_cost,
    ROUND(SUM(packaging_cost), 2) AS packaging_cost,
    ROUND(SUM(night_store_cost_inr), 2) AS store_operating_cost,
    ROUND(SUM(contribution_margin_cost_sheet), 2) AS total_contribution_margin,
    ROUND(SUM(contribution_margin_cost_sheet) / NULLIF(SUM(delivered_orders), 0), 2) AS cm_per_order
FROM v_store_night_economics
GROUP BY city
ORDER BY cm_per_order ASC;

-- [Q08] Night repeat rate since launch (distinct customer IDs)
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM v_delivered_with_refunds
    WHERE is_post_launch = TRUE
      AND is_night_order = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS customers_with_1plus_night_orders,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS customers_with_2plus_night_orders,
    ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- [Q09] Refund rate: Night vs Day since launch (parent-order attributed to avoid timestamp shift)
SELECT
    CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN refund_tx_count > 0 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(100.0 * SUM(refunded_gmv) / SUM(gmv), 2) AS refund_rate_gmv_pct
FROM v_delivered_with_refunds
WHERE is_post_launch = TRUE
GROUP BY CASE WHEN is_night_order = TRUE THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END
ORDER BY daypart DESC;

-- [Q10] Duplicate order rows removed (from Phase 2 cleaning audit table)
SELECT
    MAX(CASE WHEN metric_key = 'raw_order_rows' THEN metric_value END) AS raw_order_rows,
    MAX(CASE WHEN metric_key = 'exact_duplicate_rows_removed' THEN metric_value END) AS exact_duplicate_rows_removed,
    MAX(CASE WHEN metric_key = 'alias_tz_duplicates_resolved' THEN metric_value END) AS alias_tz_duplicates_resolved,
    MAX(CASE WHEN metric_key = 'total_duplicate_rows_removed' THEN metric_value END) AS total_duplicate_rows_removed,
    MAX(CASE WHEN metric_key = 'canonical_unique_orders' THEN metric_value END) AS canonical_unique_orders
FROM audit_phase2_metrics;

-- [Q11] Raw rows containing UTC timestamps (from Phase 2 timestamp audit table)
SELECT
    MAX(CASE WHEN metric_key = 'raw_order_rows' THEN metric_value END) AS raw_order_rows,
    MAX(CASE WHEN metric_key = 'raw_rows_with_utc_timestamps' THEN metric_value END) AS raw_rows_with_utc_timestamps,
    MAX(CASE WHEN metric_key = 'raw_rows_with_app_naive_ist' THEN metric_value END) AS raw_rows_with_app_naive_ist,
    ROUND(100.0 * MAX(CASE WHEN metric_key = 'raw_rows_with_utc_timestamps' THEN metric_value END)
          / MAX(CASE WHEN metric_key = 'raw_order_rows' THEN metric_value END), 2) AS utc_row_share_pct
FROM audit_phase2_metrics;

-- [Q12] Free-delivery experiment: night orders per assigned user (all assigned users in denominator; NO p-value claim in Phase 3)
WITH user_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM v_delivered_with_refunds
    WHERE is_post_launch = TRUE
      AND is_night_order = TRUE
    GROUP BY customer_id
),
arm_agg AS (
    SELECT
        e.experiment_group,
        COUNT(*) AS assigned_users,
        SUM(CASE WHEN COALESCE(u.night_orders, 0) = 0 THEN 1 ELSE 0 END) AS users_with_zero_night_orders,
        SUM(COALESCE(u.night_orders, 0)) AS eligible_night_orders,
        SUM(COALESCE(u.night_orders, 0)) * 1.0 / COUNT(*) AS night_orders_per_assigned_user
    FROM fact_experiment_assignments e
    LEFT JOIN user_night_orders u
      ON e.customer_id = u.customer_id
    GROUP BY e.experiment_group
)
SELECT
    a.experiment_group,
    a.assigned_users,
    a.users_with_zero_night_orders,
    a.eligible_night_orders,
    ROUND(a.night_orders_per_assigned_user, 4) AS night_orders_per_assigned_user,
    ROUND(100.0 * (
        (SELECT night_orders_per_assigned_user FROM arm_agg WHERE experiment_group = 'free_delivery')
        - (SELECT night_orders_per_assigned_user FROM arm_agg WHERE experiment_group = 'control')
    ) / (SELECT night_orders_per_assigned_user FROM arm_agg WHERE experiment_group = 'control'), 2) AS pct_lift_treatment_vs_control
FROM arm_agg a
ORDER BY a.experiment_group;
