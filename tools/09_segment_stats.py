# -*- coding: utf-8 -*-
r"""
09_segment_stats.py —— 复算手册 §5.3「价值 × 风险策略表」的全部派生数字

用法（在 C:\Users\Lenovo\Desktop\work 目录下）：
    python tools\09_segment_stats.py

它只做三件事，输出与手册 §5.3.1 / §5.3.4 逐位对照：
    1) 九格画像：人数 / GMV 占比 / 人均 GMV / 中位 R / F>=2 占比
    2) R3_M3 按沉默时长切三波（W1 181-270 / W2 271-365 / W3 366+）
    3) win-back 的样本量测算：MDE、单次触达成本上限

数据来源：data\mart\mart_user_rfm.csv（建模层已 PASS 的产物，不重算任何口径）
"""

import math
import os

import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE_DIR, "data", "mart", "mart_user_rfm.csv")


# ---------- 1) 九格画像 ----------
def seg_profile(df):
    total_gmv = df["monetary"].sum()
    g = df.groupby("segment").agg(
        n=("customer_unique_id", "size"),
        gmv=("monetary", "sum"),
        rec_med=("recency_days", "median"),
        freq2=("frequency", lambda s: (s >= 2).sum()),
        score=("avg_review_score", "mean"),
    )
    g["gmv_pct"] = g["gmv"].div(total_gmv).mul(100).round(2)
    g["arpu"] = (g["gmv"] / g["n"]).round(1)
    g["freq2_pct"] = g["freq2"].div(g["n"]).mul(100).round(2)
    g["score"] = g["score"].round(2)

    print("【1】九格画像（对照 §5.3.1；GMV 基数 = 全有效单 Σprice）")
    print("GMV 合计 = %.2f ｜ 人数 = %d" % (total_gmv, len(df)))
    print("%-8s %8s %9s %9s %9s %9s %9s"
          % ("段", "人数", "GMV占比", "人均GMV", "中位R", "F>=2占比", "均分"))
    for seg, r in g.iterrows():
        print("%-8s %8d %8.2f%% %9.1f %9.0f %8.2f%% %9.2f"
              % (seg, r["n"], r["gmv_pct"], r["arpu"],
                 r["rec_med"], r["freq2_pct"], r["score"]))
    return g


# ---------- 2) R3_M3 三波 ----------
def winback_waves(df):
    r3 = df[df["segment"] == "R3_M3"].copy()
    r3["wave"] = pd.cut(r3["recency_days"],
                        bins=[180, 270, 365, 10 ** 9],
                        labels=["W1 181-270", "W2 271-365", "W3 366+"])

    print("\n【2】R3_M3 win-back 三波（对照 §5.3.4；本格 n=%d，R 区间 %d-%d 天）"
          % (len(r3), r3["recency_days"].min(), r3["recency_days"].max()))

    for name in ["W1 181-270", "W2 271-365", "W3 366+"]:
        sub = r3[r3["wave"] == name]
        gmv_share = sub["monetary"].sum() / r3["monetary"].sum() * 100
        rep = sub["repurchase_90d"].sum() / sub["eligible_90d"].sum() * 100
        f2 = (sub["frequency"] >= 2).sum() / len(sub) * 100
        print("%-12s n=%5d ｜ 段内GMV %5.2f%% ｜ 人均 %.1f ｜ 90天再购 %.2f%% ｜ F>=2 %.2f%% ｜ 均分 %.2f"
              % (name, len(sub), gmv_share, sub["monetary"].mean(),
                 rep, f2, sub["avg_review_score"].mean()))
    return r3


# ---------- 3) 样本量与经济性 ----------
def power_two_prop(p1, p2, n):
    """两比例检验的近似 power（双侧 alpha = 0.05）"""
    pbar = (p1 + p2) / 2
    se0 = math.sqrt(2 * pbar * (1 - pbar) / n)
    se1 = math.sqrt(p1 * (1 - p1) / n + p2 * (1 - p2) / n)
    return 0.5 * (1 + math.erf((abs(p2 - p1) - 1.959963985 * se0) / se1 / math.sqrt(2)))


def mde(p1, n, power=0.80):
    lo, hi = 0.0, 0.5
    for _ in range(200):
        mid = (lo + hi) / 2
        if power_two_prop(p1, p1 + mid, n) < power:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def sizing(r3, gross_margin=0.20):
    p1 = r3["repurchase_90d"].sum() / r3["eligible_90d"].sum()
    n_all = len(r3) // 2
    m = mde(p1, n_all)

    w1 = r3[(r3["recency_days"] > 180) & (r3["recency_days"] <= 270)]
    m_w1 = mde(p1, len(w1) // 2)

    print("\n【3】样本量与经济性（对照 §5.3.4 第（3）条）")
    print("基线（段内 90 天再购）= %.2f%%" % (p1 * 100))
    print("全格 50/50 分流，单臂 n = %d ｜ MDE = %.2fpp（相对 +%.0f%%）"
          % (n_all, m * 100, m / p1 * 100))
    print("  +0.50pp 的 power = %.3f（<0.8，测不出来）" % power_two_prop(p1, p1 + 0.005, n_all))
    print("  +0.60pp 的 power = %.3f" % power_two_prop(p1, p1 + 0.006, n_all))
    print("单做 W1：n=%d，单臂 %d ｜ MDE = %.2fpp" % (len(w1), len(w1) // 2, m_w1 * 100))

    arpu = r3["monetary"].mean()
    add_gmv = m * 1000 * arpu
    add_margin = add_gmv * gross_margin
    print("按 MDE 计算：每 1000 次触达 → %.1f 个回流客 × %.0f = R$ %.0f 增量 GMV"
          % (m * 1000, arpu, add_gmv))
    print("按毛利率 %.0f%%：增量毛利 R$ %.0f ｜ 单次触达成本上限 R$ %.2f"
          % (gross_margin * 100, add_margin, add_margin / 1000))


def main():
    if not os.path.exists(SRC):
        print("找不到 %s，请在 C:\\Users\\Lenovo\\Desktop\\work 目录下运行本脚本" % SRC)
        return
    df = pd.read_csv(SRC)
    seg_profile(df)
    r3 = winback_waves(df)
    sizing(r3)


if __name__ == "__main__":
    main()
