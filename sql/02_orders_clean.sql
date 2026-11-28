-- ============================================================
-- 建模第 0 步 · orders 清洗层   mart_orders_clean
-- 1 行 = 1 个 order_id        目标行数 = 97,910
--
-- 口径来源 lib\olist_config.py v1.0（本项目唯一口径事实源，禁止另立口径）
--   观察窗   2017-01-01 00:00:00 ~ 2018-08-31 23:59:59
--   （数据末 2018-10-17 严禁作截止日；2018-09 起为采集截断）
--   有效订单 order_status NOT IN ('canceled','unavailable')
--   用户主键 customer_unique_id（严禁用 customer_id）
--
-- 本层只做三件事：筛状态、截窗口、翻译用户主键。
-- 不做任何金额聚合 —— 那是第 1 层的事，混在一起就会踩笛卡尔放大。
-- ============================================================

CREATE OR REPLACE TABLE mart_orders_clean AS
WITH base AS (
    SELECT
        o.order_id,
        o.customer_id,
        o.order_status,
        CAST(o.order_purchase_timestamp      AS TIMESTAMP) AS purchase_ts,
        CAST(o.order_approved_at             AS TIMESTAMP) AS approved_ts,
        CAST(o.order_delivered_carrier_date  AS TIMESTAMP) AS carrier_ts,
        CAST(o.order_delivered_customer_date AS TIMESTAMP) AS delivered_ts,
        CAST(o.order_estimated_delivery_date AS TIMESTAMP) AS estimated_ts
    FROM orders o
),
valid AS (
    SELECT *
    FROM base
    WHERE order_status NOT IN ('canceled', 'unavailable')
      AND purchase_ts >= TIMESTAMP '2017-01-01 00:00:00'
      AND purchase_ts <  TIMESTAMP '2018-09-01 00:00:00'
)
SELECT
    v.order_id,
    v.customer_id,
    c.customer_unique_id,
    c.customer_state,
    c.customer_city,
    v.order_status,
    v.purchase_ts,
    CAST(v.purchase_ts AS DATE) AS purchase_date,
    v.approved_ts,
    v.carrier_ts,
    v.delivered_ts,
    v.estimated_ts,
    -- 承诺时长：下单 → 预计送达（天）
    DATE_DIFF('day', CAST(v.purchase_ts AS DATE), CAST(v.estimated_ts AS DATE)) AS promised_days,
    -- 履约延迟：实际送达 − 预估送达（天），负值 = 提前
    -- ⚠️ 判定用【整天】：外部复现用的秒级判定会把迟到人数从 6,354 抬到 7,601，
    --    口径不同不能直接比（详见手册 §7.7）
    DATE_DIFF('day', CAST(v.estimated_ts AS DATE), CAST(v.delivered_ts AS DATE)) AS delay_days,
    CASE
        WHEN v.delivered_ts IS NULL THEN NULL
        WHEN DATE_DIFF('day', CAST(v.estimated_ts AS DATE), CAST(v.delivered_ts AS DATE)) > 0 THEN 1
        ELSE 0
    END AS is_late
FROM valid v
JOIN customers c ON c.customer_id = v.customer_id;

COPY mart_orders_clean TO '{{MART}}/mart_orders_clean.csv' (HEADER, DELIMITER ',');

-- 校验 1 · 行数必须等于 97,910（追溯链：99,441 → 98,207 → 97,910）
SELECT
    'C1 行数'            AS check_item,
    COUNT(*)             AS actual,
    97910                AS expected,
    CASE WHEN COUNT(*) = 97910 THEN 'PASS' ELSE 'FAIL' END AS result
FROM mart_orders_clean;

-- 校验 2 · order_id 必须唯一（1 行 = 1 订单的粒度没有被 JOIN 破坏）
SELECT
    'C2 order_id 唯一'   AS check_item,
    COUNT(*)             AS actual,
    COUNT(DISTINCT order_id) AS expected,
    CASE WHEN COUNT(*) = COUNT(DISTINCT order_id) THEN 'PASS' ELSE 'FAIL' END AS result
FROM mart_orders_clean;

-- 校验 3 · 窗口边界不许越界
SELECT
    MIN(purchase_ts) AS min_purchase,
    MAX(purchase_ts) AS max_purchase,
    CASE WHEN MIN(purchase_ts) >= TIMESTAMP '2017-01-01 00:00:00'
          AND MAX(purchase_ts) <  TIMESTAMP '2018-09-01 00:00:00'
         THEN 'PASS' ELSE 'FAIL' END AS window_result
FROM mart_orders_clean;

-- 校验 4 · 状态分布（对照手册 §4：delivered 96,211 / shipped 1,097 /
--   processing 299 / invoiced 296 / created 5 / approved 2）
SELECT
    order_status,
    COUNT(*) AS orders,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS pct
FROM mart_orders_clean
GROUP BY order_status
ORDER BY orders DESC;

-- 校验 5 · 延迟可判定性（is_late 为 NULL = 未送达，手册实测 1.74%）
SELECT
    COUNT(*)                                          AS orders,
    SUM(is_late)                                      AS late_orders,
    SUM(CASE WHEN is_late IS NULL THEN 1 ELSE 0 END)  AS unknown_orders,
    ROUND(SUM(CASE WHEN is_late IS NULL THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS unknown_pct,
    ROUND(SUM(is_late) * 100.0 / COUNT(is_late), 2)   AS late_pct_of_judgeable
FROM mart_orders_clean;
