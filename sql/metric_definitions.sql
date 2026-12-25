-- =============================================================================
-- Zippto Night Owl — Metric Definition Views (DuckDB / ANSI SQL)
-- Separates GMV, Net GMV, Gross Revenue, Net Revenue, Refunds, Discounts,
-- On-Time Delivery, Contribution Margin, Repeat Rate, and Experiment Lift.
-- =============================================================================

-- Core delivered order grain enriched with parent-linked refund ledger (0 fan-out: 1:0..1 verified)
CREATE OR REPLACE VIEW v_delivered_with_refunds AS
WITH refund_agg AS (
    SELECT
        parent_order_id,
        COUNT(*) AS refund_tx_count,
        SUM(refunded_gmv) AS refunded_gmv
    FROM fact_refunds
    WHERE is_test = FALSE
    GROUP BY parent_order_id
)
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.order_date_ist,
    o.order_hour_ist,
    o.is_night_order,
    o.is_post_launch,
    o.experiment_group,
    o.store_night_enabled,
    o.gmv,
    o.discount,
    o.delivery_fee,
    COALESCE(r.refund_tx_count, 0) AS refund_tx_count,
    COALESCE(r.refunded_gmv, 0.0) AS refunded_gmv,
    -- Net GMV (after refunds): GMV - refunded_gmv
    o.gmv - COALESCE(r.refunded_gmv, 0.0) AS net_gmv_after_refunds,
    -- Net GMV (after discounts & refunds)
    o.gmv - o.discount - COALESCE(r.refunded_gmv, 0.0) AS net_gmv_after_discounts_and_refunds,
    -- Gross revenue proxy before discounts (0.22 * GMV + delivery_fee)
    0.22 * o.gmv + o.delivery_fee AS gross_revenue_goods_plus_fee,
    -- Contractual cost-sheet net revenue: 0.22 * (GMV - discount) + delivery_fee
    o.net_revenue AS net_revenue_cost_sheet,
    -- Refund-adjusted net revenue sensitivity: reduces goods margin by 0.22 * refunded_gmv
    o.net_revenue - (0.22 * COALESCE(r.refunded_gmv, 0.0)) AS net_revenue_refund_adjusted,
    o.rider_cost,
    o.packaging_cost,
    o.cm_pre_store_cost,
    CASE
        WHEN o.delivered_minutes IS NOT NULL AND o.promised_minutes IS NOT NULL
        THEN CASE WHEN o.delivered_minutes <= o.promised_minutes THEN 1 ELSE 0 END
        ELSE NULL
    END AS is_on_time
FROM v_delivered_orders o
LEFT JOIN refund_agg r
  ON o.order_id = r.parent_order_id;
