-- ============================================================
-- 建模第 3 层 · 分析表   mart_user_rfm
-- 1 行 = 1 个 customer_unique_id     目标行数 = 94,707
--
-- 本层做两件事：① 打复购标记（主口径必须在这里固化）② R×M 分层
--
-- 分层裁决（手册 §3.5.1 / §3.5.2）：
--   R 用【业务锚点 0 / 90 / 180】分 3 档 —— 不用三分位。
--     理由：R3 占 59.5% 是事实不是缺陷，换三分位会把"六成用户半年没回来"
--     这个最重要的发现抹平。分档的作用是暴露结构，不是抹平结构。
--   M 用 NTILE(3) 分位数 —— 不用固定阈值。切点实测 58.9 / 128.8。
--   F 不参与打分（96.96% 的人 F = 1，无区分度），只保留为描述字段。
--
-- 复购标记口径（手册 §3.6，唯一主口径 = 90 天剔拆单）：
--   eligible_90d     首购距窗末 ≥ 90 天，才有资格进分母（右删失修正）
--   repurchase_90d   首购后 90 天内，在【不同日期】再次购买  ← 主口径 1.31%
--   is_repeat_date   全窗口内不同日期再购，不设窗           ← 去水版 2.17%
--   is_repeat_order  F ≥ 2 的粗口径（含同日拆单）            ← 仅对外横向对比 3.04%
--   ⛔ 三个数必须成对出现，禁止单报 3.04%
-- ============================================================

CREATE OR REPLACE TABLE mart_user_rfm AS
WITH ord AS (
    SELECT
        customer_unique_id,
        CAST(purchase_ts AS DATE) AS d,
        purchase_ts
    FROM mart_orders_clean
),
fst AS (
    SELECT customer_unique_id, MIN(d) AS first_d
    FROM ord
    GROUP BY customer_unique_id
),
snd AS (
    -- 第二个【不同日期】：先按日期去重，再取严格晚于首日的第一个日期。
    -- ⛔ 不能用"第二笔订单"代替 —— 那会误杀"首日下 3 单、第 5 天又回来买"的人
    --    （旧版因此把 2.17% 错算成 2.09%，见手册 §3.6.2）
    SELECT
        f.customer_unique_id,
        f.first_d,
        MIN(CASE WHEN o.d > f.first_d THEN o.d END) AS second_d
    FROM fst f
    JOIN ord o USING (customer_unique_id)
    GROUP BY f.customer_unique_id, f.first_d
),
flag AS (
    SELECT
        u.*,
        s.second_d,
        DATE_DIFF('day', s.first_d, s.second_d) AS gap_days,
        CASE WHEN u.frequency >= 2 THEN 1 ELSE 0 END              AS is_repeat_order,
        CASE WHEN s.second_d IS NOT NULL THEN 1 ELSE 0 END        AS is_repeat_date,
        CASE WHEN u.obs_days >= 90 THEN 1 ELSE 0 END              AS eligible_90d,
        CASE WHEN u.obs_days >= 90
              AND s.second_d IS NOT NULL
              AND DATE_DIFF('day', s.first_d, s.second_d) <= 90
             THEN 1 ELSE 0 END                                    AS repurchase_90d,
        CASE WHEN u.obs_days >= 180 THEN 1 ELSE 0 END             AS eligible_180d,
        CASE WHEN u.obs_days >= 180
              AND s.second_d IS NOT NULL
              AND DATE_DIFF('day', s.first_d, s.second_d) <= 180
             THEN 1 ELSE 0 END                                    AS repurchase_180d
    FROM mart_user_level u
    LEFT JOIN snd s USING (customer_unique_id)
),
tier AS (
    SELECT
        *,
        CASE WHEN recency_days <= 90  THEN 'R1'
             WHEN recency_days <= 180 THEN 'R2'
             ELSE 'R3' END                              AS r_tier,
        -- 【确定性修复 2026-11-28】NTILE 必须带唯一 tie-breaker。
        -- 实测：仅 ORDER BY monetary 时，monetary 并列值（58.90 / 128.80 处各十余人）
        -- 在 DuckDB 多线程执行下每次运行落档不同，同一 SQL 连跑两次 R3_M3 会出现 18,615 / 18,614 两种结果，
        -- 九格人数不可复现。加 customer_unique_id 使排序唯一，分档逐位确定。
        'M' || CAST(NTILE(3) OVER (ORDER BY monetary, customer_unique_id) AS VARCHAR) AS m_tier
    FROM flag
)
SELECT
    *,
    r_tier || '_' || m_tier AS segment,
    CASE r_tier || '_' || m_tier
        WHEN 'R1_M1' THEN 'Recent low-value'
        WHEN 'R1_M2' THEN 'Recent mid-value'
        WHEN 'R1_M3' THEN 'Champion'
        WHEN 'R2_M1' THEN 'Cooling low-value'
        WHEN 'R2_M2' THEN 'Need attention'
        WHEN 'R2_M3' THEN 'At-risk high-value'
        WHEN 'R3_M1' THEN 'Dormant low-value'
        WHEN 'R3_M2' THEN 'Hibernating'
        WHEN 'R3_M3' THEN 'Cannot lose them'
    END AS segment_name,
    CASE r_tier || '_' || m_tier
        WHEN 'R1_M1' THEN '近期活跃·低价值'
        WHEN 'R1_M2' THEN '近期活跃·中价值'
        WHEN 'R1_M3' THEN '高价值活跃'
        WHEN 'R2_M1' THEN '预警期·低价值'
        WHEN 'R2_M2' THEN '需关注'
        WHEN 'R2_M3' THEN '高价值预警'
        WHEN 'R3_M1' THEN '沉默·低价值'
        WHEN 'R3_M2' THEN '沉睡中'
        WHEN 'R3_M3' THEN '高价值沉默'
    END AS segment_cn
FROM tier;

COPY mart_user_rfm TO '{{MART}}/mart_user_rfm.csv' (HEADER, DELIMITER ',');

-- 校验 1 · 行数仍为 94,707
SELECT
    'C7 行数'            AS check_item,
    COUNT(*)             AS actual,
    94707                AS expected,
    CASE WHEN COUNT(*) = 94707 THEN 'PASS' ELSE 'FAIL' END AS result
FROM mart_user_rfm;

-- 校验 2 · ⭐ 复购四件套（对照手册 §3.6 口径总表）
--   分母 76,878 ｜ 90 天剔拆单 1,005 ｜ 剔拆单不设窗 2,054 ｜ F≥2 粗口径 2,875
SELECT
    'C8 复购口径' AS check_item,
    SUM(eligible_90d)                                     AS eligible_90d,
    76878                                                 AS expected_eligible,
    SUM(repurchase_90d)                                   AS repurchase_90d,
    1005                                                  AS expected_repurchase,
    ROUND(SUM(repurchase_90d) * 100.0 / SUM(eligible_90d), 3) AS repurchase_rate_pct,
    1.31                                                  AS expected_rate,
    SUM(is_repeat_date)                                   AS repeat_date,
    2054                                                  AS expected_repeat_date,
    SUM(is_repeat_order)                                  AS repeat_order,
    2875                                                  AS expected_repeat_order,
    CASE WHEN SUM(eligible_90d) = 76878
          AND SUM(repurchase_90d) = 1005
          AND SUM(is_repeat_date) = 2054
          AND SUM(is_repeat_order) = 2875
         THEN 'PASS' ELSE 'FAIL' END AS result
FROM mart_user_rfm;

-- 校验 3 · M 三档切点（对照手册 §3.5.1：切点 58.9 / 128.8，各 31,569 人，
--   GMV 占比 8.2% / 21.0% / 70.8%）
SELECT
    m_tier,
    COUNT(*)                                              AS users,
    ROUND(MIN(monetary), 2)                               AS m_min,
    ROUND(MAX(monetary), 2)                               AS m_max,
    ROUND(SUM(monetary), 2)                               AS gmv,
    ROUND(SUM(monetary) * 100.0 / SUM(SUM(monetary)) OVER (), 2) AS gmv_pct,
    ROUND(AVG(monetary), 2)                               AS avg_m
FROM mart_user_rfm
GROUP BY m_tier
ORDER BY m_tier;

-- 校验 4 · R 三档落位（对照手册 §3.5.2：19.4% / 21.0% / 59.5%）
SELECT
    r_tier,
    COUNT(*)                                              AS users,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2)    AS pct,
    MIN(recency_days)                                     AS r_min,
    MAX(recency_days)                                     AS r_max
FROM mart_user_rfm
GROUP BY r_tier
ORDER BY r_tier;

-- 校验 5 · 3×3 分层矩阵（这张表可以直接进报告）
SELECT
    segment,
    segment_name,
    segment_cn,
    COUNT(*)                                              AS users,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2)    AS user_pct,
    ROUND(SUM(monetary), 2)                               AS gmv,
    ROUND(SUM(monetary) * 100.0 / SUM(SUM(monetary)) OVER (), 2) AS gmv_pct,
    ROUND(AVG(avg_review_score), 2)                       AS avg_review,
    SUM(eligible_90d)                                     AS eligible_90d,
    SUM(repurchase_90d)                                   AS repurchase_90d,
    ROUND(SUM(repurchase_90d) * 100.0 / NULLIF(SUM(eligible_90d), 0), 2) AS repurchase_pct
FROM mart_user_rfm
GROUP BY segment, segment_name, segment_cn
ORDER BY segment;
