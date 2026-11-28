WITH customer_orders AS (
    SELECT c.customer_id, COUNT(o.order_id) AS order_count
    FROM dim_customer c
    LEFT JOIN fact_orders o USING (customer_id)
    GROUP BY c.customer_id
)
SELECT COUNT(*) FILTER (WHERE order_count > 1) AS repeat_customers,
       COUNT(*) AS total_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_count > 1) / NULLIF(COUNT(*), 0), 2) AS repeat_pct
FROM customer_orders;
