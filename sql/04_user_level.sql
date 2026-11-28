-- ============================================================
-- 建模第 2 层 · 用户级宽表   mart_user_level
-- 1 行 = 1 个 customer_unique_id     目标行数 = 94,707
--
-- 纪律：只读第 1 层 mart_order_level，禁止回原始表取数（手册 §5）。
--
-- 字段口径（手册 §3.5）：
--   R = 2018-08-31 − MAX(order_purchase_timestamp)，单位天，向下取整
--       ⛔ 截止日用 2018-08-31 而非数据末 2018-10-17（后者会凭空造出一批假流失）
--       ⛔ 基准用下单时间而非送达时间（送达缺失 1.74%，且会系统性推后）
--   F = COUNT(DISTINCT order_id)，非商品件数
--       ⛔ 已判定失效（p99 = 2，96.96% 的人 F = 1），仅作描述字段，不参与打分
--   M = 窗内有效订单的 Σ price，不 winsorize
--       ⛔ M 包含第二笔及以后的金额，【不能用来解释复购】（用结果解释结果，见 §7.6）
-- ============================================================

CREATE OR REPLACE TABLE mart_user_level AS
WITH agg AS (
    SELECT
        customer_unique_id,

        -- 规模
        COUNT(*)                                          AS frequency,
        SUM(n_items)                                      AS items_total,

        -- 时间
        MIN(purchase_ts)                                  AS first_order_ts,
        MAX(purchase_ts)                                  AS last_order_ts,

        -- 金额（三种口径分开存，永不混用）
        ROUND(SUM(item_price), 2)                         AS monetary,
        ROUND(SUM(item_freight), 2)                       AS freight_total,
        ROUND(SUM(payment_value), 2)                      AS payment_total,
        ROUND(SUM(gmv_delivered), 2)                      AS monetary_delivered,

        -- 履约
        SUM(CASE WHEN order_status = 'delivered' THEN 1 ELSE 0 END) AS delivered_orders,
        SUM(is_late)                                      AS late_orders,
        COUNT(is_late)                                    AS judgeable_orders,
        ROUND(AVG(delay_days), 2)                         AS avg_delay_days,

        -- 体验
        AVG(review_score)                                 AS avg_review_score,
        MIN(review_score)                                 AS min_review_score,
        COUNT(review_score)                               AS n_reviewed,

        -- 支付行为
        ROUND(AVG(installments), 2)                       AS avg_installments,
        MAX(installments)                                 AS max_installments,
        ARG_MAX(main_payment_type, payment_value)         AS top_payment_type,

        -- 地域（跨州下单的人极少，留作描述）
        COUNT(DISTINCT customer_state)                    AS n_states,
        ARG_MAX(customer_state, purchase_ts)              AS latest_state
    FROM mart_order_level
    GROUP BY customer_unique_id
)
SELECT
    *,
    -- R：观察截止日 − 最近一次下单（天）
    DATE_DIFF('day', CAST(last_order_ts AS DATE), DATE '2018-08-31')  AS recency_days,
    -- 观察时长：首购距窗末（天），用来做右删失修正的分母资格判断
    DATE_DIFF('day', CAST(first_order_ts AS DATE), DATE '2018-08-31') AS obs_days,
    -- 首单月（cohort 用）
    STRFTIME(first_order_ts, '%Y-%m')                                 AS first_order_month,
    -- 延迟订单占比（只算可判定延迟的订单，分母排除未送达）
    ROUND(late_orders * 1.0 / NULLIF(judgeable_orders, 0), 4)         AS late_order_pct,
    -- 平均订单金额
    ROUND(monetary * 1.0 / frequency, 2)                              AS avg_order_value
FROM agg
ORDER BY monetary DESC;

COPY mart_user_level TO '{{MART}}/mart_user_level.csv' (HEADER, DELIMITER ',');

-- 校验 1 · 用户数必须等于 94,707（分析基数，⛔ 禁止用 96,096 当分母）
SELECT
    'C5 用户数'          AS check_item,
    COUNT(*)             AS actual,
    94707                AS expected,
    CASE WHEN COUNT(*) = 94707 THEN 'PASS' ELSE 'FAIL' END AS result
FROM mart_user_level;

-- 校验 2 · 用户级 ΣM 必须等于订单级 Σprice（分层不许把钱算丢）
SELECT
    'C6 金额闭合'        AS check_item,
    (SELECT ROUND(SUM(monetary), 2) FROM mart_user_level)  AS user_level_sum,
    (SELECT ROUND(SUM(item_price), 2) FROM mart_order_level) AS order_level_sum,
    CASE WHEN ABS((SELECT SUM(monetary) FROM mart_user_level)
                - (SELECT SUM(item_price) FROM mart_order_level)) < 0.01
         THEN 'PASS' ELSE 'FAIL' END AS result;

-- 校验 3 · R / M / F 分位（对照手册 §3.5.1 / §3.5.2 实测值）
--   R: p25 = 116 / p50 = 221 / p75 = 347
--   M: p50 = 89.80 / p90 = 280.00 / p99 = 1005.52
--   F: p50 = 1 / p99 = 2  ← F 失效的证据
SELECT
    QUANTILE_CONT(recency_days, 0.25) AS r_p25,
    QUANTILE_CONT(recency_days, 0.50) AS r_p50,
    QUANTILE_CONT(recency_days, 0.75) AS r_p75,
    ROUND(QUANTILE_CONT(monetary, 0.50), 2) AS m_p50,
    ROUND(QUANTILE_CONT(monetary, 0.90), 2) AS m_p90,
    ROUND(QUANTILE_CONT(monetary, 0.99), 2) AS m_p99,
    QUANTILE_CONT(frequency, 0.50) AS f_p50,
    QUANTILE_CONT(frequency, 0.99) AS f_p99
FROM mart_user_level;

-- 校验 4 · F 分布（应看到 96.96% 的人只有 1 单 → F 无区分度）
SELECT
    frequency,
    COUNT(*) AS users,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS pct
FROM mart_user_level
GROUP BY frequency
ORDER BY frequency;

-- 校验 5 · R 分布快照（R3 > 180 天应约 59.5%）
SELECT
    CASE WHEN recency_days <= 90  THEN 'R1 0-90 天'
         WHEN recency_days <= 180 THEN 'R2 91-180 天'
         ELSE 'R3 > 180 天' END AS r_tier,
    COUNT(*) AS users,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS pct,
    ROUND(SUM(monetary) * 100.0 / SUM(SUM(monetary)) OVER (), 2) AS gmv_pct
FROM mart_user_level
GROUP BY r_tier
ORDER BY r_tier;
