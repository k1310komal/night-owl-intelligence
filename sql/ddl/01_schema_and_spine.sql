-- Zippto Night Owl — Phase 3 DDL & Store-Night Calendar Spine (DuckDB SQL)
-- Creates canonical tables from data/processed/ CSVs and builds the full
-- night-enabled store × operating night-date spine so zero-order nights
-- still accrue the ₹2,300 fixed store operating cost.

CREATE OR REPLACE TABLE orders_master AS
SELECT * FROM read_csv_auto('data/processed/cleaned_orders.csv', header = true);

CREATE OR REPLACE TABLE orders_delivered AS
SELECT * FROM read_csv_auto('data/processed/cleaned_delivered_orders.csv', header = true);

CREATE OR REPLACE TABLE dim_customers AS
SELECT * FROM read_csv_auto('data/processed/cleaned_customers.csv', header = true);

CREATE OR REPLACE TABLE dim_stores AS
SELECT * FROM read_csv_auto('data/processed/cleaned_stores.csv', header = true);

CREATE OR REPLACE TABLE dim_riders AS
SELECT * FROM read_csv_auto('data/processed/cleaned_riders.csv', header = true);

CREATE OR REPLACE TABLE experiment_assignment AS
SELECT * FROM read_csv_auto('data/processed/cleaned_experiment_assignment.csv', header = true);

CREATE OR REPLACE TABLE cost_rider_by_hour AS
SELECT * FROM read_csv_auto('data/processed/cleaned_cost_rider_by_hour.csv', header = true);

CREATE OR REPLACE VIEW v_operating_night_dates AS
SELECT CAST(d AS DATE) AS night_date_ist
FROM generate_series(
    DATE '2026-09-28',
    (SELECT MAX(CAST(order_date_ist AS DATE)) FROM orders_delivered),
    INTERVAL 1 DAY
) AS t(d);

CREATE OR REPLACE VIEW v_store_night_spine AS
SELECT
    s.store_id,
    s.city,
    d.night_date_ist,
    2300.0 AS night_store_cost_inr
FROM dim_stores s
CROSS JOIN v_operating_night_dates d
WHERE s.night_enabled = true;

CREATE OR REPLACE VIEW v_store_night_unit_economics AS
WITH night_orders AS (
    SELECT
        store_id,
        CAST(order_date_ist AS DATE) AS night_date_ist,
        COUNT(*) AS delivered_orders,
        SUM(gmv) AS gmv,
        SUM(discount) AS discount,
        SUM(delivery_fee) AS delivery_fee,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM orders_delivered
    WHERE is_post_launch = true
      AND is_night_order = true
      AND store_night_enabled = true
    GROUP BY store_id, CAST(order_date_ist AS DATE)
)
SELECT
    sp.store_id,
    sp.city,
    sp.night_date_ist,
    COALESCE(no.delivered_orders, 0) AS delivered_orders,
    COALESCE(no.delivered_orders, 0) = 0 AS is_zero_order_night,
    COALESCE(no.gmv, 0.0) AS gmv,
    COALESCE(no.discount, 0.0) AS discount,
    COALESCE(no.delivery_fee, 0.0) AS delivery_fee,
    COALESCE(no.net_revenue, 0.0) AS net_revenue,
    COALESCE(no.rider_cost, 0.0) AS rider_cost,
    COALESCE(no.packaging_cost, 0.0) AS packaging_cost,
    sp.night_store_cost_inr,
    CASE WHEN COALESCE(no.delivered_orders, 0) > 0
         THEN ROUND(sp.night_store_cost_inr / no.delivered_orders, 2)
         ELSE NULL END AS allocated_store_cost_per_order,
    ROUND(
        COALESCE(no.net_revenue, 0.0)
        - COALESCE(no.rider_cost, 0.0)
        - COALESCE(no.packaging_cost, 0.0)
        - sp.night_store_cost_inr,
        2
    ) AS contribution_margin
FROM v_store_night_spine sp
LEFT JOIN night_orders no
  ON sp.store_id = no.store_id
 AND sp.night_date_ist = no.night_date_ist;
