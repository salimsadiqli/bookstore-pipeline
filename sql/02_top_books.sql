SELECT p.product_id, p.title, SUM(o.quantity * o.unit_price) AS revenue_azn
FROM fact_orders o
JOIN dim_product p USING (product_id)
WHERE o.status = 'completed'
GROUP BY p.product_id, p.title
ORDER BY revenue_azn DESC, p.product_id
LIMIT 5;
