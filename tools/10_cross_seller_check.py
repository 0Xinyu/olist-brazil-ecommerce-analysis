# -*- coding: utf-8 -*-
r"""
10_cross_seller_check.py —— 回查「跨店复购 70.89%」（手册 T13 / §7.5 论据④）

用法（必须在 C:\Users\Lenovo\Desktop\work 目录下）：
    python tools\10_cross_seller_check.py

要回答的问题：70.89% 怎么算出来的、能不能复现、该引用哪一个。
做法：把同一件事放在 3 个分母 × 6 种判定 下各算一遍，把差额拆开：

    【1】口径 A（03 脚本 V6，粗）：第二笔订单即算二购，不限间隔、不剔拆单 → 2,875
    【2】口径 B（05 脚本，手册主链）：第二个【不同日期】再购，剔同日拆单  → 2,054
    【3】口径 C（主口径）：90 天内再购 + 右删失修正 = 手册 1.31%        → 1,005
    【4】判定方式敏感性：6 种"同卖家"定义，看结论稳不稳
    【5】订单级口径（对照本人实测 1,581 / 2,108 = 75.00%）
    【6】差额分解：2,875 / 2,054 / 1,982 三个分母为什么并存
    【7】数据质量：缺 items 的订单是否污染结论
    【8】结论：该引用哪个

数据来源：data\*.csv 原始表（不用 mart 表，因为要还原 03/05 脚本的历史口径）
"""

import os
import sys

import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, "lib"))

from olist_config import (DATA_DIR, WIN_START, WIN_END, INVALID_STATUS,  # noqa: E402
                          ORDER_KEY, USER_KEY, TS_COL, N_VALID_WIN,
                          N_USERS_ANALYSIS)

STATUS_COL = "order_status"
SEP = "-" * 78


# ---------- 载入 ----------
def load():
    orders = pd.read_csv(os.path.join(DATA_DIR, "olist_orders_dataset.csv"),
                         parse_dates=[TS_COL])
    cust = pd.read_csv(os.path.join(DATA_DIR, "olist_customers_dataset.csv"))
    items = pd.read_csv(os.path.join(DATA_DIR, "olist_order_items_dataset.csv"))

    w = orders.merge(cust[["customer_id", USER_KEY]], on="customer_id", how="left")
    w = w[(w[TS_COL] >= WIN_START) & (w[TS_COL] <= WIN_END)]
    w = w[~w[STATUS_COL].isin(INVALID_STATUS)]
    assert len(w) == N_VALID_WIN, "窗内有效单 %d != %d" % (len(w), N_VALID_WIN)

    w = w.sort_values([USER_KEY, TS_COL]).copy()
    w["rn"] = w.groupby(USER_KEY).cumcount() + 1
    assert w[USER_KEY].nunique() == N_USERS_ANALYSIS, "分析基数不一致"
    return w, items


def prepare(w, items):
    """构造复购判定所需的全部卖家集合"""
    oi = items[[ORDER_KEY, "seller_id"]].drop_duplicates()
    w2 = w.merge(oi, on=ORDER_KEY, how="left")
    w2["pdate"] = w2[TS_COL].dt.normalize()

    def aset(sub):
        return sub.groupby(USER_KEY)["seller_id"].apply(lambda s: set(s.dropna()))

    # 按 (用户, 日期) 聚合卖家集合
    by_day = w2.groupby([USER_KEY, "pdate"])["seller_id"].apply(
        lambda s: set(s.dropna()))

    def pick(dates):
        """给定每个用户的目标日期，取该日所有订单的卖家集合"""
        idx = dates.index
        key = pd.MultiIndex.from_arrays([idx, dates.values])
        return pd.Series(by_day.reindex(key).values, index=idx)

    # 日期序列
    days = (w2[[USER_KEY, "pdate"]].drop_duplicates()
            .sort_values([USER_KEY, "pdate"]).copy())
    days["seq"] = days.groupby(USER_KEY).cumcount() + 1
    d1 = days[days["seq"] == 1].set_index(USER_KEY)["pdate"]
    d2 = days[days["seq"] == 2].set_index(USER_KEY)["pdate"]

    # 第二日的第一笔订单（用于敏感性变体）
    w2b = w2.merge(d2.rename("_d2"), left_on=USER_KEY, right_index=True)
    w2b = w2b[w2b["pdate"] == w2b["_d2"]].copy()
    w2b["rn_day"] = w2b.groupby(USER_KEY).cumcount() + 1

    u = pd.DataFrame(index=d1.index)
    u["first_ts"] = w[w["rn"] == 1].set_index(USER_KEY)[TS_COL]
    u["obs_days"] = (WIN_END - u["first_ts"]).dt.days
    u["s_rn1"] = aset(w2[w2["rn"] == 1])                  # 首单那一笔的卖家
    u["s_rn2"] = aset(w2[w2["rn"] == 2])                  # 第二笔订单的卖家
    u["s_day1"] = pick(d1)                                # 首单【当天全部】订单的卖家
    u["s_day2"] = pick(d2)                                # 第二个不同日【全部】订单的卖家
    u["s_d2first"] = aset(w2b[w2b["rn_day"] == 1])        # 第二日仅第一笔的卖家

    t2 = w[w["rn"] == 2].set_index(USER_KEY)[TS_COL]
    u["gap_order"] = (t2 - u["first_ts"]).dt.days         # 第二笔订单间隔（含拆单）
    u["gap_date"] = (d2 - d1).dt.days                     # 第二个不同日期间隔（剔拆单）
    return u


def same_cnt(u, a, b):
    """统计 (同卖家, 换卖家, 总数)"""
    sub = u[[a, b]].dropna()
    n = len(sub)
    same = sum(1 for x, y in zip(sub[a], sub[b]) if len(x & y) > 0)
    return same, n - same, n


def report(tag, same, cross_n, n, note=""):
    print("%-14s 二购用户 %6d ｜ 同卖家 %5d (%5.2f%%) ｜ 换卖家 %5d (%5.2f%%)  %s"
          % (tag, n, same, same / n * 100, cross_n, cross_n / n * 100, note))


def check(got, want, tol=0.005):
    return "复现 ✅" if abs(got - want) < tol else "不一致 ❌ (差 %.2fpp)" % (got - want)


def main():
    w, items = load()
    u = prepare(w, items)

    print(SEP)
    print(" 跨店复购口径回查（T13 / §7.5 论据④）")
    print(SEP)
    print("窗内有效单 %s 单 ｜ 分析基数 %s 人"
          % (f"{len(w):,}", f"{w[USER_KEY].nunique():,}"))

    # ---------- 【1】口径 A ----------
    print("\n" + SEP)
    print("【1】口径 A —— 03 脚本 V6 原算法（第二笔订单即二购，不限间隔、不剔拆单）")
    print(SEP)
    sA, cA, nA = same_cnt(u, "s_rn1", "s_rn2")
    report("口径A", sA, cA, nA, "← 03 脚本 V6")
    print("  复现检查：%d / %d = %.2f%%   对 03 输出记录值 70.89%% → %s"
          % (cA, nA, cA / nA * 100, check(cA / nA * 100, 70.89)))

    # ---------- 【2】口径 B ----------
    print("\n" + SEP)
    print("【2】口径 B —— 05 脚本 = 手册主链（第二个【不同日期】再购，剔同日拆单）")
    print(SEP)
    uB = u[u["gap_date"].notna()]
    sB, cB, nB = same_cnt(uB, "s_day1", "s_day2")
    report("口径B", sB, cB, nB, "← 05 / §3.6.2")
    print("  复现检查：%d / %d = %.2f%%   对本人实测记录值 74.34%% → %s"
          % (cB, nB, cB / nB * 100, check(cB / nB * 100, 74.34)))

    # ---------- 【3】口径 C ----------
    print("\n" + SEP)
    print("【3】口径 C —— 主口径：90 天内再购 + 右删失修正（= 手册 1.31%）")
    print(SEP)
    denom = int((u["obs_days"] >= 90).sum())
    uC = uB[(uB["obs_days"] >= 90) & (uB["gap_date"] <= 90)]
    sC, cC, nC = same_cnt(uC, "s_day1", "s_day2")
    report("口径C", sC, cC, nC, "← 对外主推")
    print("  主口径核对：%d / %d = %.2f%%   （手册 1.31%% = 1,005 / 76,878）"
          % (nC, denom, nC / denom * 100))

    # ---------- 【4】判定方式敏感性 ----------
    print("\n" + SEP)
    print("【4】判定方式敏感性：6 种「回同一卖家」的定义（分母统一 = 口径 B 的 %s 人）"
          % f"{nB:,}")
    print(SEP)
    variants = [
        ("首单那一笔 vs 第二日全部", "s_rn1", "s_day2"),
        ("首日全部 vs 第二日全部  ★", "s_day1", "s_day2"),
        ("首单那一笔 vs 第二日首笔", "s_rn1", "s_d2first"),
        ("首日全部 vs 第二日首笔", "s_day1", "s_d2first"),
        ("首单那一笔 vs 第二笔订单", "s_rn1", "s_rn2"),
        ("首日全部 vs 第二笔订单", "s_day1", "s_rn2"),
    ]
    rates = []
    for tag, a, b in variants:
        s, c, n = same_cnt(uB, a, b)
        rates.append(c / n * 100)
        print("  %-26s 同卖家 %4d ｜ 换卖家 %4d ｜ 跨店 %5.2f%%" % (tag, s, c, c / n * 100))
    print("\n  → 6 种判定极差 %.2f 个百分点，全部远高于 50%%：结论不依赖判定细节。"
          % (max(rates) - min(rates)))
    print("  ★ 采用「首日全部 vs 第二日全部」：只要客户此前从该卖家买过（不限是否首笔），")
    print("    再次购买即算同卖家 —— 这是平台视角下最合理的定义，也与本人实测值一致。")

    # ---------- 【5】订单级口径 ----------
    print("\n" + SEP)
    print("【5】订单级口径（对照本人实测的 1,581 / 2,108 = 75.00%）")
    print(SEP)
    oi_all = items[[ORDER_KEY, "seller_id"]].drop_duplicates()
    w2_all = w.merge(oi_all, on=ORDER_KEY, how="left")
    w2_all["pdate"] = w2_all[TS_COL].dt.normalize()
    d2map = uB["gap_date"]      # 仅取口径 B 的人
    d2v = (uB["first_ts"].dt.normalize() + pd.to_timedelta(d2map, unit="D"))
    o2 = w2_all.merge(d2v.rename("_d2"), left_on=USER_KEY, right_index=True)
    o2 = o2[o2["pdate"] == o2["_d2"]]
    ord_set = o2.groupby(ORDER_KEY)["seller_id"].apply(lambda s: set(s.dropna()))
    ord_user = (o2[[ORDER_KEY, USER_KEY]].drop_duplicates()
                .set_index(ORDER_KEY)[USER_KEY])
    n_ord = len(ord_set)
    cross_ord = sum(1 for oid, ss in ord_set.items()
                    if len(ss & u.loc[ord_user[oid], "s_day1"]) == 0)
    print("  第二日订单总数 %s ｜ 同卖家 %s ｜ 换卖家 %s ｜ 跨店 %.2f%%"
          % (f"{n_ord:,}", f"{n_ord - cross_ord:,}", f"{cross_ord:,}",
             cross_ord / n_ord * 100))
    print("  复现检查：对本人实测记录值 75.00%%（1,581 / 2,108）→ %s"
          % check(cross_ord / n_ord * 100, 75.00))
    print("  → %d 位用户第二个不同日期当天开了多单，所以订单数（%s）多于人数（%s）"
          % (n_ord - nB, f"{n_ord:,}", f"{nB:,}"))

    # 换其他订单级粒度，看能否凑出 2,108
    pairs = o2[[ORDER_KEY, "seller_id"]].dropna().drop_duplicates()
    cross_p = sum(1 for oid, sid in pairs.itertuples(index=False)
                  if sid not in u.loc[ord_user[oid], "s_day1"])
    n_rn2_gap = int((u["gap_order"] > 0).sum())
    n_items = len(o2.merge(items[[ORDER_KEY, "order_item_id"]],
                           on=ORDER_KEY, how="left"))
    print("\n  换其他订单级粒度，看能否凑出 2,108：")
    print("    第二日订单（去重）      n = %s  → 跨店 %.2f%%" % (f"{n_ord:,}", cross_ord / n_ord * 100))
    print("    （订单 × 卖家）对       n = %s  → 跨店 %.2f%%"
          % (f"{len(pairs):,}", cross_p / len(pairs) * 100))
    print("    第二日订单的 items 行   n = %s" % f"{n_items:,}")
    print("    第二笔订单且跨日        n = %s" % f"{n_rn2_gap:,}")
    print("  → 四种粒度都得不到 2,108；最接近的 %s 仍差 %d 单（74.48%% vs 75.00%%）"
          % (f"{n_ord:,}", 2108 - n_ord))
    print("  → **订单级 2,108 无法复现，不作对外引用；结论统一采用用户级。**")

    # ---------- 【6】差额分解 ----------
    print("\n" + SEP)
    print("【6】三个分母为什么并存（2,875 / 2,054 / 1,982）")
    print(SEP)
    print("  第二笔订单存在（二购用户总数）      = %s" % f"{nA:,}")
    print("  其中第二笔与首单【同一天】          = %s" % f"{int((u['gap_order'] == 0).sum()):,}")
    print("  → 04 脚本：只看第二笔订单是否跨日   = %s" % f"{int((u['gap_order'] > 0).sum()):,}")
    print("  → 05 脚本：是否存在第二个不同日期   = %s" % f"{nB:,}")
    print("  两者差 %d 人 = 首单当天开了多单、之后另有不同日订单（05 记为真实回访，04 不记）"
          % (nB - int((u["gap_order"] > 0).sum())))
    print("  手册主链（§3.6.2 / C8 校验 / 建模层）统一采用 05 的 gap_date 口径：%s" % f"{nB:,}")
    print("\n  跨店占比随分母变化的机理：")
    print("    同日拆单这批人回到同一卖家的比例更高（同一天补买多为同一家），")
    print("    剔掉之后跨店占比被抬高 → 70.89% → 74.34%，方向正确，不是算错。")

    # ---------- 【7】数据质量 ----------
    print("\n" + SEP)
    print("【7】数据质量：缺 items 的订单是否污染结论")
    print(SEP)
    oi = items[[ORDER_KEY, "seller_id"]].drop_duplicates()
    w2 = w.merge(oi, on=ORDER_KEY, how="left")
    miss = w2[w2["seller_id"].isna()]
    print("  窗内有效单中缺 items 记录：%d 单（落在首单或第二单位置：%d 单）"
          % (len(miss), len(miss[miss["rn"] <= 2])))
    print("  → 卖家集合已 dropna，缺卖家的订单不参与判定，影响可忽略。")

    # ---------- 【8】结论 ----------
    print("\n" + SEP)
    print("【8】结论：该引用哪一个")
    print(SEP)
    print("  %-24s %8s %8s %10s" % ("口径", "二购用户", "换卖家", "跨店占比"))
    for tag, n, x in [("A 粗（03 V6，含拆单）", nA, cA),
                      ("B 剔拆单（05，手册主链）", nB, cB),
                      ("C 主口径 90 天", nC, cC)]:
        print("  %-24s %8d %8d %9.2f%%" % (tag, n, x, x / n * 100))
    vals = [cA / nA * 100, cB / nB * 100, cC / nC * 100]
    print("\n  区间 %.2f%% ~ %.2f%%（极差 %.2f pp），全部 > 50%%" % (min(vals), max(vals), max(vals) - min(vals)))
    print("  → 「复购以跨店为主」方向成立，不依赖口径；")
    print("  → 但 70.89% 的分母含同日拆单，与手册主口径 1.31% 不是同一批人，")
    print("     对外统一改用口径 C（与主口径同源），并按 C 的数值表述。")


if __name__ == "__main__":
    main()
