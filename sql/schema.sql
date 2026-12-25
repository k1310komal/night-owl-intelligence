-- Canonical copy of database/schema.sql (see database/schema.sql for full DDL)
-- Kept in sql/schema.sql to satisfy the Phase 3 SQL folder layout.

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

CREATE TABLE IF NOT EXISTS fact_refunds (
    refund_id VARCHAR PRIMARY KEY,
    parent_order_id VARCHAR NOT NULL,
    customer_id VARCHAR NOT NULL,
    store_id VARCHAR NOT NULL,
    city VARCHAR NOT NULL,
    refund_created_at_ist VARCHAR NOT NULL,
    refund_date_ist DATE NOT NULL,
    refund_hour_ist INTEGER NOT NULL,
    refunded_gmv DOUBLE NOT NULL,
    is_test BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_store_operating_costs (
    store_id VARCHAR NOT NULL,
    city VARCHAR NOT NULL,
    night_date_ist DATE NOT NULL,
    night_store_cost_inr DOUBLE NOT NULL,
    PRIMARY KEY (store_id, night_date_ist)
);

CREATE TABLE IF NOT EXISTS audit_phase2_metrics (
    metric_key VARCHAR PRIMARY KEY,
    metric_value BIGINT NOT NULL,
    source_artifact VARCHAR NOT NULL,
    notes VARCHAR NOT NULL
);
