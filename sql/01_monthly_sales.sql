SELECT date_trunc('month', d.date_key::timestamp)::date AS month,
       COALESCE(SUM(o.quantity * o.unit_price) FILTER (WHERE o.status = 'completed'), 0.00) AS revenue_azn,
       COUNT(*) AS order_count
FROM fact_orders o
JOIN dim_date d ON d.date_key = o.order_date
GROUP BY 1
ORDER BY 1;
