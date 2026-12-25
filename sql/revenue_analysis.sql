-- Revenue & GMV breakdown across weeks, cities, and promo codes (IST)

-- Weekly GMV, Discounts, Refunds, and Net Revenue trend (16 operating weeks)
SELECT
    DATE_TRUNC('week', order_date_ist) AS week_start_ist,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_night_order = TRUE THEN 1 ELSE 0 END) AS night_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(discount), 2) AS total_discounts,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv,
    ROUND(SUM(gmv - refunded_gmv), 2) AS net_gmv_after_refunds,
    ROUND(SUM(net_revenue_cost_sheet), 2) AS net_revenue
FROM v_delivered_with_refunds
GROUP BY 1
ORDER BY 1;

-- City × Daypart Revenue Matrix (Post-Launch)
SELECT
    city,
    CASE WHEN is_night_order = TRUE THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(discount), 2) AS discounts,
    ROUND(SUM(delivery_fee), 2) AS delivery_fees,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv,
    ROUND(SUM(net_revenue_cost_sheet), 2) AS net_revenue
FROM v_delivered_with_refunds
WHERE is_post_launch = TRUE
GROUP BY 1, 2
ORDER BY 1, 2 DESC;
