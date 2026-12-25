-- =============================================================================
-- Zippto Night Owl — Phase 3 Analytical Database Schema (DuckDB DDL)
-- File: database/schema.sql (canonical copy mirrored in sql/schema.sql)
--
-- Data Model: Star-like analytical schema separating clean order facts,
-- linked refund ledger facts (parent Oxxxxxxx <- child Oxxxxxxx-R),
-- conformed dimensions (customers, stores, riders, hourly rider cost),
-- experiment assignments, and the complete store-night operating cost spine.
--
-- Timezone rule: All timestamps are standardized Asia/Kolkata (+05:30).
-- Night window: [00:00:00, 04:00:00) IST (00:00 inclusive, 04:00 exclusive).
-- Launch timestamp: 2026-09-28 00:00:00+05:30.
-- =============================================================================

CREATE TABLE IF NOT EXISTS dim_customers (
    customer_id VARCHAR PRIMARY KEY,
    city VARCHAR NOT NULL,
    signup_date DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_stores (
    store_id VARCHAR PRIMARY KEY,
    city VARCHAR NOT NULL,
    night_enabled BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_riders (
    rider_id VARCHAR PRIMARY KEY,
    city VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_rider_hourly_costs (
    hour INTEGER PRIMARY KEY CHECK (hour BETWEEN 0 AND 23),
    rider_cost_per_order DOUBLE NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_experiment_assignments (
    customer_id VARCHAR PRIMARY KEY,
    experiment_group VARCHAR NOT NULL CHECK (experiment_group IN ('control', 'free_delivery')),
    assigned_at DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_orders (
    order_id VARCHAR PRIMARY KEY,
    customer_id VARCHAR NOT NULL,
    store_id VARCHAR NOT NULL,
    rider_id VARCHAR NOT NULL,
    city VARCHAR NOT NULL,
    created_at_ist VARCHAR NOT NULL,
    order_date_ist DATE NOT NULL,
    order_hour_ist INTEGER NOT NULL CHECK (order_hour_ist BETWEEN 0 AND 23),
    source_system VARCHAR NOT NULL,
    status VARCHAR NOT NULL CHECK (status IN ('DELIVERED', 'CANCELLED', 'REFUNDED')),
    gmv DOUBLE NOT NULL,
    discount DOUBLE NOT NULL,
    delivery_fee DOUBLE NOT NULL,
    promo_code VARCHAR,
    promised_minutes INTEGER,
    delivered_minutes DOUBLE,
    is_test BOOLEAN NOT NULL,
    is_night_order BOOLEAN NOT NULL,
    is_post_launch BOOLEAN NOT NULL,
    experiment_group VARCHAR,
    store_night_enabled BOOLEAN NOT NULL,
    net_revenue DOUBLE NOT NULL,
    rider_cost DOUBLE NOT NULL,
    packaging_cost DOUBLE NOT NULL,
    cm_pre_store_cost DOUBLE NOT NULL
);

-- Separate linked refund ledger (10,005 non-test -R rows matched 100% to parent delivered orders)
CREATE TABLE IF NOT EXISTS fact_refunds (
    refund_id VARCHAR PRIMARY KEY,
    parent_order_id VARCHAR NOT NULL,
    customer_id VARCHAR NOT NULL,
    store_id VARCHAR NOT NULL,
    city VARCHAR NOT NULL,
    refund_created_at_ist VARCHAR NOT NULL,
    refund_date_ist DATE NOT NULL,
    refund_hour_ist INTEGER NOT NULL,
    refunded_gmv DOUBLE NOT NULL, -- Stored as positive INR magnitude (ABS of raw negative gmv)
    is_test BOOLEAN NOT NULL
);

-- Complete store-night operating cost spine (16 night-enabled stores x 56 operating nights = 896 rows)
-- Retains zero-order store-nights so ₹2,300 fixed store cost is never dropped.
CREATE TABLE IF NOT EXISTS fact_store_operating_costs (
    store_id VARCHAR NOT NULL,
    city VARCHAR NOT NULL,
    night_date_ist DATE NOT NULL,
    night_store_cost_inr DOUBLE NOT NULL,
    PRIMARY KEY (store_id, night_date_ist)
);

-- Phase 2 Cleaning & Timestamp Audit Table (preserves exact raw-level counts for Q10 & Q11)
CREATE TABLE IF NOT EXISTS audit_phase2_metrics (
    metric_key VARCHAR PRIMARY KEY,
    metric_value BIGINT NOT NULL,
    source_artifact VARCHAR NOT NULL,
    notes VARCHAR NOT NULL
);

-- Reusable Analytical Views
CREATE OR REPLACE VIEW v_delivered_orders AS
SELECT *
FROM fact_orders
WHERE is_test = FALSE
  AND status = 'DELIVERED';

CREATE OR REPLACE VIEW v_store_night_economics AS
WITH night_orders AS (
    SELECT
        store_id,
        order_date_ist AS night_date_ist,
        COUNT(*) AS delivered_orders,
        SUM(gmv) AS gmv,
        SUM(discount) AS discount,
        SUM(delivery_fee) AS delivery_fee,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM v_delivered_orders
    WHERE is_post_launch = TRUE
      AND is_night_order = TRUE
      AND store_night_enabled = TRUE
    GROUP BY store_id, order_date_ist
),
night_refunds AS (
    SELECT
        o.store_id,
        o.order_date_ist AS night_date_ist,
        COUNT(*) AS refund_count,
        SUM(r.refunded_gmv) AS refunded_gmv
    FROM fact_refunds r
    INNER JOIN v_delivered_orders o
      ON r.parent_order_id = o.order_id
    WHERE r.is_test = FALSE
      AND o.is_post_launch = TRUE
      AND o.is_night_order = TRUE
      AND o.store_night_enabled = TRUE
    GROUP BY o.store_id, o.order_date_ist
)
SELECT
    sc.store_id,
    sc.city,
    sc.night_date_ist,
    COALESCE(no.delivered_orders, 0) AS delivered_orders,
    CASE WHEN COALESCE(no.delivered_orders, 0) = 0 THEN TRUE ELSE FALSE END AS is_zero_order_night,
    COALESCE(no.gmv, 0.0) AS gmv,
    COALESCE(no.discount, 0.0) AS discount,
    COALESCE(no.delivery_fee, 0.0) AS delivery_fee,
    COALESCE(no.net_revenue, 0.0) AS net_revenue,
    COALESCE(no.rider_cost, 0.0) AS rider_cost,
    COALESCE(no.packaging_cost, 0.0) AS packaging_cost,
    COALESCE(nr.refund_count, 0) AS refund_count,
    COALESCE(nr.refunded_gmv, 0.0) AS refunded_gmv,
    sc.night_store_cost_inr,
    CASE WHEN COALESCE(no.delivered_orders, 0) > 0
         THEN sc.night_store_cost_inr / no.delivered_orders
         ELSE NULL END AS allocated_store_cost_per_order,
    COALESCE(no.net_revenue, 0.0)
        - COALESCE(no.rider_cost, 0.0)
        - COALESCE(no.packaging_cost, 0.0)
        - sc.night_store_cost_inr AS contribution_margin_cost_sheet
FROM fact_store_operating_costs sc
LEFT JOIN night_orders no
  ON sc.store_id = no.store_id AND sc.night_date_ist = no.night_date_ist
LEFT JOIN night_refunds nr
  ON sc.store_id = nr.store_id AND sc.night_date_ist = nr.night_date_ist;
