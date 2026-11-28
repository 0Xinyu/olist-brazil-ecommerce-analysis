# -*- coding: utf-8 -*-
r"""
olist_config.py — Olist 项目口径唯一事实源 (Single Source of Truth)

用法（每个 notebook / 脚本开头都这么写）：
    import sys
    sys.path.insert(0, r'C:\Users\Lenovo\Desktop\work\lib')   # 改成你的实际路径
    from olist_config import *

    boot()          # 打印当前口径，确认版本

铁律：所有口径数字从这里取，禁止手写。
配套规范见 Olist_RUNBOOK_跑代码前必读.md
版本 v1.0  |  2026-10-24
"""

import os
import pandas as pd

# ============================================================
# 一、观察窗
# ============================================================
WIN_START = pd.Timestamp("2017-01-01 00:00:00")
WIN_END   = pd.Timestamp("2018-08-31 23:59:59")

# 数据最后一天。禁止用作任何分析的截止日 —— 只用来做截断检查。
DATA_MAX  = pd.Timestamp("2018-10-17")

# 窗口外月份的定性（⚠️ 已由观察窗自动排除，这里只是"窗口边界的选定依据"，不要再写一遍过滤）
WINDOW_BOUNDARY_NOTES = {
    "2016-09": "试运行，4 单（有效 2）",
    "2016-10": "真实业务但孤立：324 单，前后为空月 → 留作敏感性分析，不进主口径",
    "2016-11": "无数据（0 单）—— 不是被剔除，是本来就没有",
    "2016-12": "1 单",
    "2018-09": "采集截断：16 单，其中 15 单 canceled",
    "2018-10": "采集截断：4 单，全部 canceled",
}
# 末尾截断硬证据：2018-09 之后共 20 单，19 单 canceled（95%）
TAIL_CENSORED_EVIDENCE = {"total": 20, "canceled": 19, "canceled_pct": 0.95}

EXCLUDED_MONTHS = ["2016-09", "2016-11", "2016-12", "2018-09", "2018-10"]

# 促销月：报数时必须单独标注，不与其他月混排
PROMO_MONTHS = ["2017-11", "2017-12", "2018-01"]

# ============================================================
# 二、有效性规则
# ============================================================
INVALID_STATUS = {"canceled", "unavailable"}     # 有效订单 = status 不属于此集合
USER_KEY       = "customer_unique_id"            # 严禁用 customer_id
ORDER_KEY      = "order_id"
TS_COL         = "order_purchase_timestamp"      # R 的基准时间戳（下单，非送达）

# ============================================================
# 三、cohort 观察期（2018-02 裁决：不加安全期，保留 14 个 cohort）
# ============================================================
# 筛选用的是【月份】：cohort_month + MAX_GAP_MONTHS <= 2018-08  → cohort_month <= 2018-02
# 下面两个天数是"验证用"的基准，不是筛选条件（详见 filter_cohort 的说明）
MIN_OBS_DAYS     = 180     # 6 个月的近似天数，仅用于打印校验信息
SAFETY_BUFFER    = 0       # 安全期 = 0 天。详见 RUNBOOK §1
MIN_OBS_WITH_BUF = MIN_OBS_DAYS + SAFETY_BUFFER

MAX_GAP_MONTHS   = 6       # 留存最多算到 gap=6

# 边界 cohort 实测（2026-10-24 真实数据验证，可直接引用）
BOUNDARY_FACTS = {
    "2018-02": {"size": 6357, "obs_min": 184, "obs_median": 197, "obs_max": 211,
                "gap6_month": "2018-08", "observable": True},
    "2018-03": {"size": 6931, "obs_min": 153, "obs_max": 183,
                "gap6_month": "2018-09", "observable": False,
                "note": "即使 945 人 obs_days>=180，gap=6 仍落在窗外，不可用"},
}

# ============================================================
# 四、追溯链基准值（体检实测，已交叉校验闭合）
# 跑完任何一步都用 assert_universe() 对一遍
# ============================================================
N_ORDERS_ALL      = 99_441   # 全部订单
N_INVALID_ALL     = 1_234    # 全窗口无效
N_VALID_ALL       = 98_207   # 全窗口有效
N_ORDERS_WIN      = 99_092   # 窗内订单
N_VALID_WIN       = 97_910   # ★ 窗内有效订单（主口径）
N_VALID_WIN_ITEMS = 97_905   # 窗内有效且缺 items 后（-5）

N_USERS_ALL       = 96_096   # customer_unique_id 全量
N_USERS_NO_VALID  = 1_106    # 无任何有效订单
N_USERS_ANY_VALID = 94_990   # 有有效订单（全窗口）
N_USERS_PRE_FIRST = 293      # 窗口前首单（其中 10 人窗内也买过）
N_USERS_WIN_FIRST = 94_697   # 窗口内首单（cohort 候选）
N_USERS_ANALYSIS  = 94_707   # ★ 窗内有效订单用户（分析基数）= 94_697 + 10

N_COHORT_14M      = 56_337   # 可观测满 6 个月（2017-01 ~ 2018-02）★ 主口径
N_COHORT_13M      = 49_980   # 敏感性对照：剔除 2018-02

OVERALL_REPEAT_RATE = 0.0304   # 粗值 2,875 / 94,707，只作描述性引用
FREIGHT_RATIO       = 0.1425   # 运费占应收 14.25%

MIN_SAMPLE_SIZE   = 30       # 小于此值标注"样本不足"，不参与排名

# ============================================================
# 五、路径
# ============================================================
DATA_DIR = r"C:\Users\Lenovo\Desktop\work\data"
OUT_DIR  = r"C:\Users\Lenovo\Desktop\work\output"


# ============================================================
# 六、核心工具函数
# ============================================================

def boot():
    """每次跑代码第一行调用。打印当前口径，防止用错版本。"""
    print("=" * 62)
    print(" Olist 口径 v1.0  |  2026-10-24")
    print("=" * 62)
    print(f" 观察窗     {WIN_START.date()} → {WIN_END.date()}   (数据末 {DATA_MAX.date()} 禁止作截止日)")
    print(f" 有效订单   status ∉ {sorted(INVALID_STATUS)}")
    print(f" 用户主键   {USER_KEY}")
    print(f" 窗内有效单 {N_VALID_WIN:,}    分析基数 {N_USERS_ANALYSIS:,}")
    print(f" cohort     {N_COHORT_14M:,} 人 / 14 个月（2018-02 保留，安全期 0 天）")
    print(f" 最小观察期 {MIN_OBS_WITH_BUF} 天  (2018-02 最坏 184 天，达标)")
    print(f" R 定义     {WIN_END.date()} − MAX({TS_COL})，单位天")
    print(f" F 维度     ⛔ 已失效，禁止用于打分")
    print("=" * 62)


def valid_orders(orders: pd.DataFrame) -> pd.DataFrame:
    """过滤有效订单。任何分析的第一步。"""
    return orders[~orders["order_status"].isin(INVALID_STATUS)].copy()


def in_window(df: pd.DataFrame, col: str = TS_COL) -> pd.DataFrame:
    """限制在观察窗内。"""
    return df[(df[col] >= WIN_START) & (df[col] <= WIN_END)].copy()


def add_obs_days(cohort: pd.DataFrame, first_col: str = "first_order_ts") -> pd.DataFrame:
    """
    给 cohort 表逐用户计算观察天数（用于验证，不用于筛选）。
    """
    df = cohort.copy()
    df["obs_days"] = (WIN_END - df[first_col]).dt.days
    return df


def max_cohort_month(gap: int = MAX_GAP_MONTHS):
    """可观测到 gap 月的最大 cohort 月份。gap=6 时返回 2018-02。"""
    return WIN_END.to_period("M") - gap


def filter_cohort(cohort: pd.DataFrame,
                  cohort_col: str = "cohort_month",
                  first_col: str = "first_order_ts",
                  drop_boundary: bool = False,
                  verbose: bool = True) -> pd.DataFrame:
    """
    cohort 筛选（v1.1 修正 — 已用真实数据验证）

    正确条件：cohort_month + MAX_GAP_MONTHS <= 观察窗末月
              即 cohort_month <= 2018-02  →  14 个 cohort / 56,337 人 ✅

    ⛔ 不要用 obs_days >= 180 逐人过滤！
       实测 2018-03 有 945 人 obs_days = 180~183 天，看起来达标，
       但他们的 gap=6 落在 2018-09，超出观察窗（2018-08），根本观测不到。
       因为留存是按【自然月 gap】定义的，不是按天数。
       → obs_days 只用于验证和展示，绝不用于筛选。

    参数 drop_boundary=True 时剔除 2018-02，得到 13 cohort / 49,980 人（敏感性对照）。
    """
    df = add_obs_days(cohort, first_col)
    mx = max_cohort_month()

    cm = df[cohort_col]
    if not pd.api.types.is_period_dtype(cm):
        cm = cm.dt.to_period("M")
        df = df.copy(); df[cohort_col] = cm

    cond = cm <= mx
    if drop_boundary:
        cond &= cm < mx
    kept = df[cond].copy()

    if verbose:
        print(f"[cohort 过滤] cohort_month <= {mx}"
              + ("（已剔边界月，敏感性对照）" if drop_boundary else ""))
        print(f"  保留 {len(kept):,} / {len(df):,} 人，{kept[cohort_col].nunique()} 个 cohort")
        if verbose and len(kept):
            g = (kept.groupby(cohort_col)["obs_days"]
                     .agg(cohort_size="size", obs_min="min", obs_median="median")
                     .reset_index())
            print(g.to_string(index=False))
            boundary = kept[kept["obs_days"] < MIN_OBS_DAYS + 30]
            if len(boundary):
                print(f"  ⚠️ {len(boundary):,} 人观察期余量 <30 天（贴近门槛），已在敏感性分析中覆盖")
    return kept


def recency(user_orders: pd.DataFrame) -> pd.Series:
    """
    计算 R。user_orders 需含 USER_KEY 和 TS_COL，且已是窗内有效订单。
    R = WIN_END − MAX(order_purchase_timestamp)，单位天，向下取整。
    """
    last = user_orders.groupby(USER_KEY)[TS_COL].max()
    return ((WIN_END - last).dt.days).rename("R")


def monetary(items: pd.DataFrame, col: str = "price") -> pd.Series:
    """
    计算 M。默认主口径 Σ price（不含运费）。
    备口径：monetary(payments, col='payment_value')，含运费 —— 必须跑对照。
    """
    return items.groupby(USER_KEY)[col].sum().rename("M")


def frequency(orders: pd.DataFrame) -> pd.Series:
    """
    计算 F。⚠️ 已判定失效（96.96% 用户仅购 1 次），仅描述性统计，禁止用于打分。
    """
    return orders.groupby(USER_KEY)[ORDER_KEY].nunique().rename("F")


# ============================================================
# 七、输出规范
# ============================================================

def show(df, title="", caliber="", n=None, max_rows=None):
    """
    标准打印。禁止裸 print(df)。

    show(df, title="各分层人数与均值", caliber="窗内有效订单 / 94,707 用户")
    """
    bar = "─" * 62
    print(bar)
    if title:
        print(f"【{title}】")
    print(f"口径：{caliber or '（未标注 — 请补）'}")
    print(f"n = {n if n is not None else len(df):,}")
    print(bar)
    d = df.head(max_rows) if max_rows else df
    print(d.to_string())
    print(bar)


def assert_join(before: int, after: int, label="JOIN"):
    """
    JOIN 完立刻调用。防止 items 一单多行导致的笛卡尔放大。
    """
    if before != after:
        raise AssertionError(
            f"⛔ {label} 行数变了：{before:,} → {after:,}（差 {after-before:,}）。"
            f"多半是一单多行未聚合，先 groupby 再 JOIN。"
        )
    print(f"✅ {label} 行数一致：{before:,}")


def assert_universe(orders: pd.DataFrame = None, users: pd.DataFrame = None):
    """
    跑完建表后调用，自动核对追溯链。任一对不上就报错停下。
    传人 orders/orders+users 才做对应校验；不传则只打印基准值。
    """
    print("=" * 62)
    print(" 追溯链校验")
    print("=" * 62)
    print(f" 基准：窗内有效单 {N_VALID_WIN:,} ｜ 分析基数 {N_USERS_ANALYSIS:,} ｜ cohort {N_COHORT_14M:,}")
    print(f" 自检：94,697 + 10 = {94_697+10:,} (=94,707)")
    print(f"       94,697 + 293 = {94_697+293:,} (=94,990)")
    print(f"       96,096 − 94,990 = {96_096-94_990:,} (=1,106)")

    if orders is not None:
        v = valid_orders(orders)
        w = in_window(v)
        assert len(v) == N_VALID_ALL, f"⛔ 全窗口有效单 {len(v):,} ≠ {N_VALID_ALL:,}"
        assert len(w) == N_VALID_WIN, f"⛔ 窗内有效单 {len(w):,} ≠ {N_VALID_WIN:,}"
        print(f" ✅ 订单侧通过：{len(v):,} → 窗内 {len(w):,}")

    if users is not None and orders is not None:
        w = in_window(valid_orders(orders))
        m = w.merge(users[[ "customer_id", USER_KEY ]], on="customer_id", how="left")
        n = m[USER_KEY].nunique()
        assert n == N_USERS_ANALYSIS, f"⛔ 窗内有效订单用户 {n:,} ≠ {N_USERS_ANALYSIS:,}"
        print(f" ✅ 用户侧通过：{n:,}")
    print("=" * 62)


def log(task: str, out: str, caliber: str, n=None):
    """
    每次产出记一行到 output/LOG.md。这是作品集的工程化痕迹，面试能加分。
    """
    os.makedirs(OUT_DIR, exist_ok=True)
    p = os.path.join(OUT_DIR, "LOG.md")
    new = not os.path.exists(p)
    with open(p, "a", encoding="utf-8") as f:
        if new:
            f.write("# 产出日志\n\n| 日期 | 任务 | 产出 | 口径 | n |\n|---|---|---|---|---|\n")
        from datetime import datetime
        f.write(f"| {datetime.now():%Y-%m-%d} | {task} | {out} | {caliber} | "
                f"{n if n is not None else '—'} |\n")
    print(f"📝 已记录：{out}")


# ============================================================
# 八、分层（R×M 二维，动作导向命名）
# ============================================================

R_BINS  = [0, 90, 180, 10**9]      # 业务锚点，不是三分位
R_LABELS = ["R1_≤90天", "R2_91-180天", "R3_>180天"]
M_Q     = 3                         # M 用分位数分 3 档

# 动作导向命名。禁止使用"重要价值/重要保持"等传统 RFM 名（那些名字隐含 F，而 F 已失效）
ACTION_MAP = {
    ("R1_≤90天",    "M3_高"): "核心存量 → 维系",
    ("R1_≤90天",    "M2_中"): "稳定贡献 → 提升客单",
    ("R1_≤90天",    "M1_低"): "新客/低活 → 培育",
    ("R2_91-180天", "M3_高"): "预警高价值 → 主动召回",
    ("R2_91-180天", "M2_中"): "预警中价值 → 促销触达",
    ("R2_91-180天", "M1_低"): "自然衰退 → 低成本触达",
    ("R3_>180天",   "M3_高"): "沉睡高价值 → 重点召回",
    ("R3_>180天",   "M2_中"): "沉睡中价值 → 批量唤醒",
    ("R3_>180天",   "M1_低"): "已流失 → 不投放",
}


def segment(user_df: pd.DataFrame, r_col="R", m_col="M") -> pd.DataFrame:
    """
    R×M 二维分层。R 用业务锚点分档，M 用分位数分档 —— 这是解决"分层没区分度"的关键。
    输出含 segment（动作导向命名）。
    """
    df = user_df.copy()
    df["R_bin"] = pd.cut(df[r_col], bins=R_BINS, labels=R_LABELS, right=True, include_lowest=True)
    df["M_bin"] = pd.qcut(df[m_col], q=M_Q,
                          labels=[f"M{i}_{lab}" for i, lab in zip([1, 2, 3], ["低", "中", "高"])])
    df["segment"] = [ACTION_MAP.get((r, m), "未分类") for r, m in zip(df["R_bin"], df["M_bin"])]
    return df
