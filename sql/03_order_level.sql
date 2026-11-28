-- ============================================================
-- 建模第 1 层 · 订单级宽表   mart_order_level
-- 1 行 = 1 个 order_id      目标行数 = 97,910
--
-- 铁律（手册 §5）：金额必须【先在各自表内按 order_id 聚合】，再 JOIN。
--   反例：order_items × order_payments 直连，一单 2 商品 + 2 次支付 → 4 行，
--   price 被算两遍、GMV 翻倍。这是本项目第一大坑。
--
-- 本层只读 mart_orders_clean（清洗层）+ 3 张明细表，不回原始 orders。
-- ============================================================

CREATE OR REPLACE TABLE mart_order_level AS
WITH items AS (
    SELECT
        order_id,
        COUNT(*)                   AS n_items,
        SUM(price)                 AS item_price,
        SUM(freight_value)         AS item_freight,
        COUNT(DISTINCT product_id) AS n_products,
        COUNT(DISTINCT seller_id)  AS n_sellers
    FROM order_items
    GROUP BY order_id
),
pay AS (
    SELECT
        order_id,
        COUNT(*)                             AS n_payments,
        SUM(payment_value)                   AS payment_value,
        MAX(payment_installments)            AS installments,
        ARG_MAX(payment_type, payment_value) AS main_payment_type
    FROM order_payments
    GROUP BY order_id
),
rev AS (
    -- 一单可能出现多条评价，取最新一条（手册 §2.3）
    SELECT order_id, review_score
    FROM (
        SELECT
            order_id,
            review_score,
            ROW_NUMBER() OVER (
                PARTITION BY order_id
                ORDER BY review_answer_timestamp DESC NULLS LAST, review_id DESC
            ) AS rn
        FROM order_reviews
    )
    WHERE rn = 1
)
SELECT
    c.order_id,
    c.customer_unique_id,
    c.customer_state,
    c.customer_city,
    c.order_status,
    c.purchase_ts,
    c.purchase_date,
    c.approved_ts,
    c.carrier_ts,
    c.delivered_ts,
    c.estimated_ts,
    c.promised_days,
    c.delay_days,
    c.is_late,
    DATE_DIFF('day', c.purchase_ts, c.delivered_ts) AS delivery_days,

    i.n_items,
    i.n_products,
    i.n_sellers,
    ROUND(i.item_price, 2)   AS item_price,
    ROUND(i.item_freight, 2) AS item_freight,
    ROUND(COALESCE(i.item_price, 0) + COALESCE(i.item_freight, 0), 2) AS item_total,

    p.n_payments,
    ROUND(p.payment_value, 2) AS payment_value,
    p.installments,
    p.main_payment_type,

    r.review_score,

    -- GMV 口径（裁决 T5）：只报 delivered，且用 Σprice，不用 Σpayment_value
    CASE WHEN c.order_status = 'delivered'
         THEN ROUND(COALESCE(i.item_price, 0), 2) ELSE 0 END AS gmv_delivered
FROM mart_orders_clean c
LEFT JOIN items i ON i.order_id = c.order_id
LEFT JOIN pay   p ON p.order_id = c.order_id
LEFT JOIN rev   r ON r.order_id = c.order_id;

COPY mart_order_level TO '{{MART}}/mart_order_level.csv' (HEADER, DELIMITER ',');

-- 校验 1 · 行数必须仍是 97,910（JOIN 不许改粒度）
SELECT
    'C3 行数'        AS check_item,
    COUNT(*)         AS actual,
    97910            AS expected,
    CASE WHEN COUNT(*) = 97910 THEN 'PASS' ELSE 'FAIL' END AS result
FROM mart_order_level;

-- 校验 2 · ⭐ 笛卡尔放大检验：宽表 Σprice 必须【完全等于】源表 Σprice
--   只要这里出现任何偏差，就说明 JOIN 把金额算重复了
SELECT
    'C4 金额未放大' AS check_item,
    (SELECT ROUND(SUM(item_price), 2) FROM mart_order_level) AS wide_table_sum,
    (SELECT ROUND(SUM(oi.price), 2)
       FROM order_items oi
      WHERE oi.order_id IN (SELECT order_id FROM mart_orders_clean)) AS source_sum,
    CASE WHEN ABS((SELECT SUM(item_price) FROM mart_order_level)
                - (SELECT SUM(oi.price) FROM order_items oi
                    WHERE oi.order_id IN (SELECT order_id FROM mart_orders_clean))) < 0.01
         THEN 'PASS' ELSE 'FAIL' END AS result;

-- 校验 3 · 两个 GMV 口径（对照手册 T5 裁决：delivered Σprice = 13,181,027.13）
SELECT
    ROUND(SUM(item_price), 2)     AS gmv_all_valid,
    13449529.68                   AS expected_all_valid,
    ROUND(SUM(gmv_delivered), 2)  AS gmv_delivered,
    13181027.13                   AS expected_delivered,
    ROUND(SUM(payment_value), 2)  AS payment_total,
    CASE WHEN ABS(SUM(gmv_delivered) - 13181027.13) < 1 THEN 'PASS' ELSE 'FAIL' END AS result
FROM mart_order_level;

-- 校验 4 · 覆盖率与评分缺失（评分不是每单都有，属正常）
SELECT
    COUNT(*)                                              AS orders,
    SUM(CASE WHEN item_price   IS NULL THEN 1 ELSE 0 END) AS missing_price,
    SUM(CASE WHEN payment_value IS NULL THEN 1 ELSE 0 END) AS missing_payment,
    SUM(CASE WHEN review_score IS NULL THEN 1 ELSE 0 END) AS missing_review,
    ROUND(AVG(review_score), 3)                           AS avg_review_score
FROM mart_order_level;
