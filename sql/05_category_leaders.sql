WITH book_sales AS (
    SELECT p.category, p.product_id, p.title, SUM(o.quantity * o.unit_price) AS revenue_azn
    FROM fact_orders o
    JOIN dim_product p USING (product_id)
    WHERE o.status = 'completed'
    GROUP BY p.category, p.product_id, p.title
),
ranked_books AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY category ORDER BY revenue_azn DESC, product_id) AS rank
    FROM book_sales
)
SELECT category, product_id, title, revenue_azn
FROM ranked_books
WHERE rank = 1
ORDER BY category;
