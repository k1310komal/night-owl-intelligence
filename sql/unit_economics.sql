-- Unit Economics & Complete Store-Night Cost Allocation (DuckDB SQL)

-- Store-level profitability across all 16 night-enabled stores (56 operating nights each)
SELECT
    store_id,
    city,
    COUNT(*) AS nights_on_spine,
    SUM(CASE WHEN is_zero_order_night = TRUE THEN 1 ELSE 0 END) AS zero_order_nights,
    SUM(delivered_orders) AS night_orders,
    ROUND(SUM(delivered_orders) * 1.0 / COUNT(*), 2) AS avg_orders_per_night,
    ROUND(SUM(net_revenue), 2) AS net_revenue,
    ROUND(SUM(rider_cost), 2) AS rider_cost,
    ROUND(SUM(packaging_cost), 2) AS packaging_cost,
    ROUND(SUM(night_store_cost_inr), 2) AS fixed_store_cost,
    ROUND(SUM(contribution_margin_cost_sheet), 2) AS contribution_margin,
    ROUND(SUM(contribution_margin_cost_sheet) / NULLIF(SUM(delivered_orders), 0), 2) AS cm_per_order
FROM v_store_night_economics
GROUP BY store_id, city
ORDER BY contribution_margin ASC;

-- Store-night allocation formula check (sum of allocated per-order cost == total fixed cost)
SELECT
    COUNT(*) AS active_store_nights,
    SUM(delivered_orders) AS total_night_orders,
    ROUND(SUM(night_store_cost_inr), 2) AS spine_fixed_store_cost,
    ROUND(SUM(allocated_store_cost_per_order * delivered_orders), 2) AS reaggregated_allocated_cost
FROM v_store_night_economics
WHERE delivered_orders > 0;
