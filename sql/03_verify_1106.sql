-- 验证「1,106 名无任何有效订单用户」确实只有 canceled/unavailable 订单
WITH u AS (
    SELECT c.customer_unique_id,
           COUNT(*)                                                   AS n_orders,
           SUM(CASE WHEN o.order_status NOT IN ('canceled','unavailable')
                    THEN 1 ELSE 0 END)                                AS n_valid,
           STRING_AGG(DISTINCT o.order_status, ',' ORDER BY o.order_status)
                                                                      AS statuses
    FROM orders o
    JOIN customers c ON c.customer_id = o.customer_id
    GROUP BY c.customer_unique_id
)
SELECT statuses,
       COUNT(*)                                                       AS users,
       SUM(n_orders)                                                  AS orders
FROM u
WHERE n_valid = 0
GROUP BY statuses
ORDER BY users DESC;