SELECT c.city,
       COALESCE(SUM(o.quantity * o.unit_price) FILTER (WHERE o.status = 'completed'), 0.00) AS revenue_azn,
       COUNT(DISTINCT c.customer_id) AS customer_count
FROM dim_customer c
LEFT JOIN fact_orders o USING (customer_id)
GROUP BY c.city
ORDER BY revenue_azn DESC, c.city;
