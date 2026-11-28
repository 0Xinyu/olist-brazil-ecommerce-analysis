# -*- coding: utf-8 -*-
"""
Olist 阶段 4 · 图表生成（中文版 / Chinese labels）
================================================================
与 tools/make_charts.py 同源，仅把图内文字译为中文、改用中文字体，
并输出到独立目录，避免覆盖英文原图（英文看板仍引用英文图）。

数据源：
  data/mart/mart_order_level.csv   第 1 层订单级宽表
  data/mart/mart_user_rfm.csv      第 3 层用户分析表
  data/*.csv                       品类 Top10 与「全历史首单」需回原始表
输出：
  output/figs_cn/*.png             200 dpi，全中文标签，供中文版看板引用
运行：
  cd C:\\Users\\Lenovo\\Desktop\\work
  python tools\\make_charts_cn.py
"""
import os
import sys

import duckdb
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import FuncFormatter

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ---------------------------------------------------------------- 路径
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MART = os.path.join(BASE, "data", "mart")
RAW = os.path.join(BASE, "data")
FIG = os.path.join(BASE, "output", "figs_cn")
os.makedirs(FIG, exist_ok=True)

# ---------------------------------------------------------------- 配色
NAVY = "#1B3A5C"
BLUE = "#2E6E9E"
LBLUE = "#8FB8D6"
PALE = "#D9E4EE"
ORANGE = "#D9822B"
RED = "#B23A48"
GREEN = "#4E7A4E"
GRAY = "#5A5A5A"
LGRAY = "#BDBDBD"

plt.rcParams.update({
    "figure.dpi": 200,
    "savefig.dpi": 200,
    "font.family": "sans-serif",
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC"],
    "axes.unicode_minus": False,
    "font.size": 10,
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.titlecolor": NAVY,
    "axes.labelsize": 10,
    "axes.labelcolor": GRAY,
    "axes.edgecolor": LGRAY,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": "#E5E5E5",
    "grid.linewidth": 0.8,
    "axes.axisbelow": True,
    "xtick.color": GRAY,
    "ytick.color": GRAY,
    "legend.frameon": False,
    "legend.fontsize": 9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})

FOOT = ("数据来源：Olist 巴西电商公开数据集（Kaggle）  ·  "
        "观察窗 2017-01-01 至 2018-08-31  ·  仅有效订单")

# 品类英文 -> 中文（覆盖常见品类，未命中则回退英文）
CN_CAT = {
    "health_beauty": "健康与美妆",
    "computers_accessories": "电脑及配件",
    "furniture_decor": "家具与装饰",
    "watches_gifts": "手表与礼品",
    "housewares": "家居用品",
    "bed_bath_table": "床品/浴室/桌布",
    "sports_leisure": "运动休闲",
    "auto": "汽车用品",
    "garden_tools": "园艺工具",
    "toys": "玩具",
    "cool_stuff": "潮酷好物",
    "perfumery": "香水香氛",
    "baby": "母婴用品",
    "stationery": "文具",
    "pet_shop": "宠物用品",
    "office_furniture": "办公家具",
    "electronics": "电子产品",
    "fashion_bags_accessories": "时尚箱包配饰",
    "home_appliances": "家用电器",
    "home_construction": "家装建材",
    "books_general_interest": "图书（大众兴趣）",
    "books_technical": "图书（专业）",
    "books_imported": "进口图书",
    "food": "食品",
    "food_drink": "食品饮料",
    "drinks": "饮品",
    "furniture_bedroom": "卧室家具",
    "furniture_living_room": "客厅家具",
    "furniture_mattress_and_upholstery": "床垫与软包家具",
    "kitchen_dining_laundry_garden_furniture": "厨卫/洗衣/庭院家具",
    "home_comfort": "居家舒适",
    "home_appliances_2": "家用电器 2",
    "construction_tools_construction": "建筑工具",
    "construction_tools_lights": "照明工具",
    "construction_tools_safety": "安全工具",
    "costruction_tools_garden": "园艺建筑工具",
    "costruction_tools_tools": "建筑工具",
    "diy": "DIY",
    "art": "艺术品",
    "arts_and_craftmanship": "工艺美术",
    "music": "音乐",
    "musical_instruments": "乐器",
    "dvds_blu_ray": "DVD/蓝光",
    "cds_dvds_musicals": "CD/DVD 音乐剧",
    "cine_photo": "摄影影像",
    "consoles_games": "主机与游戏",
    "computers": "电脑",
    "tablets_printing_image": "平板/打印/影像",
    "telephony": "电话通讯",
    "fixed_telephony": "固定电话",
    "audio": "音响",
    "signaling_and_security": "信号与安防",
    "security_and_services": "安防与服务",
    "air_conditioning": "空调",
    "small_appliances": "小家电",
    "small_appliances_home_oven_and_coffee": "烤箱/咖啡小家电",
    "luggage_accessories": "箱包配件",
    "fashion_shoes": "时尚鞋履",
    "fashion_male_clothing": "时尚男装",
    "fashion_female_clothing": "时尚女装",
    "fashion_childrens_clothes": "时尚童装",
    "fashion_underwear_beach": "内衣/泳装",
    "fashion_sport": "运动时尚",
    "christmas_supplies": "圣诞用品",
    "party_supplies": "派对用品",
    "flowers": "鲜花",
    "industry_commerce_and_business": "工商业用品",
    "agro_industry_and_commerce": "农工商业",
    "market_place": "集市",
    "unknown": "未知品类",
}


def cn_cat(name):
    return CN_CAT.get(name, name.replace("_", " ").title())


def save(fig, name, extra=""):
    """统一页脚（放 figure 外，避免与 x 轴标签相撞）"""
    txt = FOOT + (("  ·  " + extra) if extra else "")
    fig.text(0.005, -0.035, txt, fontsize=7, color="#8A8A8A", ha="left", va="top")
    p = os.path.join(FIG, name)
    fig.savefig(p, bbox_inches="tight", pad_inches=0.22)
    plt.close(fig)
    print(f"  ✔ {name}")


def thousands(x, pos=None):
    return f"{x:,.0f}"


# ---------------------------------------------------------------- 视图
def connect():
    con = duckdb.connect()
    con.execute(f"CREATE VIEW ol AS SELECT * FROM read_csv_auto('{MART}/mart_order_level.csv')")
    con.execute(f"CREATE VIEW oc AS SELECT * FROM read_csv_auto('{MART}/mart_orders_clean.csv')")
    con.execute(f"CREATE VIEW ul AS SELECT * FROM read_csv_auto('{MART}/mart_user_rfm.csv')")
    con.execute(f"CREATE VIEW items AS SELECT * FROM read_csv_auto('{RAW}/olist_order_items_dataset.csv')")
    con.execute(f"CREATE VIEW prod AS SELECT * FROM read_csv_auto('{RAW}/olist_products_dataset.csv')")
    con.execute(f"CREATE VIEW cat AS SELECT * FROM read_csv_auto('{RAW}/product_category_name_translation.csv')")
    con.execute(f"CREATE VIEW orders_raw AS SELECT * FROM read_csv_auto('{RAW}/olist_orders_dataset.csv')")
    con.execute(f"CREATE VIEW cust_raw AS SELECT * FROM read_csv_auto('{RAW}/olist_customers_dataset.csv')")
    return con


# ================================================================ 图 1
def fig01_gmv_monthly(con):
    df = con.sql("""
        SELECT strftime(purchase_date, '%Y-%m') AS m,
               COUNT(*) AS orders, SUM(item_price) AS gmv
        FROM ol GROUP BY 1 ORDER BY 1
    """).df()
    fig, ax = plt.subplots(figsize=(10, 5.2))
    x = np.arange(len(df))
    ax.bar(x, df["gmv"], color=BLUE, width=0.68, label="GMV（R$）", zorder=3)
    ax.set_xticks(x)
    ax.set_xticklabels(df["m"], rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("GMV（R$）")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v/1e6:.1f}M"))
    ax.set_ylim(0, df["gmv"].max() * 1.20)

    ax2 = ax.twinx()
    ax2.plot(x, df["orders"], color=ORANGE, marker="o", ms=3.2, lw=1.6,
             label="订单量", zorder=4)
    ax2.set_ylabel("订单量", color=ORANGE)
    ax2.tick_params(axis="y", colors=ORANGE)
    ax2.grid(False)
    ax2.set_ylim(0, df["orders"].max() * 1.16)

    bf = list(df["m"]).index("2017-11")
    ax.annotate(f"黑色星期五\n2017-11 · R$ {df['gmv'].iloc[bf]/1e6:.2f}M",
                xy=(bf, df["gmv"].iloc[bf] * 0.99),
                xytext=(bf - 4.4, df["gmv"].max() * 1.02),
                fontsize=8.5, color=RED, fontweight="bold", ha="center",
                arrowprops=dict(arrowstyle="->", color=RED, lw=1.2,
                                connectionstyle="arc3,rad=-0.15"))
    ax.set_title("月度成交额与订单量")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", ncol=2)
    save(fig, "01_gmv_monthly.png", "柱=GMV，线=订单量")


# ================================================================ 图 2
def fig02_category(con):
    df = con.sql("""
        WITH v AS (SELECT order_id FROM oc)
        SELECT COALESCE(t.product_category_name_english, 'unknown') AS cat,
               SUM(i.price) AS gmv, COUNT(DISTINCT i.order_id) AS orders
        FROM items i
        JOIN v ON i.order_id = v.order_id
        LEFT JOIN prod p ON i.product_id = p.product_id
        LEFT JOIN cat t ON p.product_category_name = t.product_category_name
        GROUP BY 1 ORDER BY gmv DESC
    """).df()
    tot = df["gmv"].sum()
    top = df.head(10).copy()
    top["share"] = top["gmv"] / tot

    fig, ax = plt.subplots(figsize=(9.2, 5.4))
    y = np.arange(len(top))[::-1]
    ax.barh(y, top["gmv"], color=[BLUE] * len(top), height=0.66, zorder=3)
    ax.barh(y[0], top["gmv"].iloc[0], color=NAVY, height=0.66, zorder=3)
    ax.set_yticks(y)
    ax.set_yticklabels([cn_cat(c) for c in top["cat"]], fontsize=9)
    ax.set_xlabel("GMV（R$）")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v/1e6:.1f}M"))
    ax.set_xlim(0, top["gmv"].max() * 1.26)
    for yy, g, s in zip(y, top["gmv"], top["share"]):
        ax.text(g + top["gmv"].max() * 0.015, yy, f"{s*100:.1f}%", va="center",
                fontsize=8.6, color=GRAY)
    ax.set_title("成交额 Top 10 品类")
    ax.text(0.985, 0.03, f"Top 10 合计 = {top['gmv'].sum()/tot*100:.1f}%  ·  "
                         f"全部 {len(df)} 个品类 = R$ {tot/1e6:.2f}M",
            transform=ax.transAxes, ha="right", fontsize=8.2, color=NAVY)
    save(fig, "02_category_top10.png", f"共 {len(df)} 个品类，金额为商品价（不含运费）")


# ================================================================ 图 3
def fig03_state(con):
    df = con.sql("""
        SELECT customer_state AS st, SUM(item_price) AS gmv, COUNT(*) AS orders
        FROM ol GROUP BY 1 ORDER BY gmv DESC
    """).df()
    tot = df["gmv"].sum()
    top = df.head(10).copy()
    other = tot - top["gmv"].sum()

    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    y = np.arange(len(top))[::-1]
    ax.barh(y, top["gmv"], color=[BLUE] * len(top), height=0.66, zorder=3)
    ax.barh(y[0], top["gmv"].iloc[0], color=NAVY, height=0.66, zorder=3)
    ax.barh(-1, other, color=LGRAY, height=0.66, zorder=3)
    ax.set_yticks(list(y) + [-1])
    ax.set_yticklabels(list(top["st"]) + ["其他 17 州"], fontsize=9.5)
    ax.set_xlabel("GMV（R$）")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v/1e6:.1f}M"))
    ax.set_xlim(0, top["gmv"].max() * 1.20)
    for yy, g in zip(list(y) + [-1], list(top["gmv"]) + [other]):
        ax.text(g + top["gmv"].max() * 0.012, yy, f"{g/tot*100:.1f}%", va="center",
                fontsize=8.6, color=GRAY if yy >= 0 else "#8A8A8A")
    ax.axhline(-0.5, color=LGRAY, lw=0.8, ls=":")
    ax.set_title("成交额的地区集中度（按用户所在州）")
    ax.text(0.985, 0.05, f"SP 一州 = {top['gmv'].iloc[0]/tot*100:.1f}%  ·  "
                         f"Top 10 州 = {top['gmv'].sum()/tot*100:.1f}%",
            transform=ax.transAxes, ha="right", fontsize=8.6, color=NAVY)
    save(fig, "03_state_gmv.png", "27 个州，金额为商品价（不含运费）")


# ================================================================ 图 4
def fig04_payment(con):
    pay = con.sql("""
        SELECT main_payment_type AS t, COUNT(*) AS n, AVG(installments) AS inst
        FROM ol WHERE main_payment_type IS NOT NULL GROUP BY 1 ORDER BY n DESC
    """).df()
    inst = con.sql("""
        SELECT installments AS k, COUNT(*) AS n FROM ol
        WHERE installments IS NOT NULL GROUP BY 1 ORDER BY 1
    """).df()
    tot = pay["n"].sum()

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.6),
                                 gridspec_kw={"width_ratios": [1, 1.3]})
    labels = {"credit_card": "信用卡", "boleto": "银行账单 Boleto",
              "voucher": "代金券", "debit_card": "借记卡"}
    y = np.arange(len(pay))[::-1]
    cols = [NAVY, BLUE, LBLUE, LGRAY]
    a1.barh(y, pay["n"], color=cols[:len(pay)], height=0.62, zorder=3)
    a1.set_yticks(y)
    a1.set_yticklabels([labels.get(t, t) for t in pay["t"]], fontsize=9)
    a1.set_xlabel("订单量")
    a1.xaxis.set_major_formatter(FuncFormatter(thousands))
    a1.set_xlim(0, pay["n"].max() * 1.32)
    for yy, n in zip(y, pay["n"]):
        a1.text(n + pay["n"].max() * 0.02, yy, f"{n/tot*100:.1f}%", va="center",
                fontsize=9.2, color=GRAY, fontweight="bold")
    a1.set_title("支付方式构成", fontsize=11)

    k = inst[(inst["k"] >= 1) & (inst["k"] <= 12)]
    n_full = int(k.loc[k["k"] == 1, "n"].iloc[0])
    avg_all = float(con.sql("SELECT AVG(installments) FROM ol WHERE installments IS NOT NULL").fetchone()[0])
    bars = a2.bar(k["k"], k["n"], color=BLUE, width=0.68, zorder=3)
    bars[0].set_color(NAVY)
    a2.set_xlabel("分期期数")
    a2.set_ylabel("订单量")
    a2.set_xticks(range(1, 13))
    a2.yaxis.set_major_formatter(FuncFormatter(thousands))
    for xx, nn in zip(k["k"], k["n"]):
        a2.text(xx, nn + k["n"].max() * 0.022, f"{nn/tot*100:.1f}", ha="center",
                fontsize=7.6, color=GRAY)
    a2.set_ylim(0, k["n"].max() * 1.14)
    a2.set_title("分期采用情况（1 = 一次性付清）", fontsize=11)
    a2.text(0.97, 0.72, f"一次性付清 = {n_full/tot*100:.1f}%\n"
                        f"平均分期 = {avg_all:.2f} 期",
            transform=a2.transAxes, ha="right", fontsize=8.6, color=NAVY)

    fig.suptitle("用户支付方式与分期行为",
                 fontsize=13, fontweight="bold", color=NAVY, y=1.03)
    save(fig, "04_payment_mix.png", "每单主支付方式，标签为订单占比（%）")


# ================================================================ 图 5
def fig05_repurchase(con):
    ns = [7, 14, 30, 45, 60, 90, 120, 150, 180, 270, 360]
    rows = []
    for n in ns:
        r = con.sql(f"""
            SELECT COUNT(*), SUM(CASE WHEN gap_days <= {n} THEN 1 ELSE 0 END)
            FROM ul WHERE obs_days >= {n}
        """).fetchone()
        rows.append((n, r[0], int(r[1] or 0)))
    d = pd.DataFrame(rows, columns=["n", "elig", "rep"])
    d["rate"] = d["rep"] / d["elig"] * 100

    gaps = con.sql("SELECT gap_days FROM ul WHERE gap_days IS NOT NULL").df()["gap_days"].to_numpy()
    p50 = float(np.median(gaps))
    p75 = float(np.percentile(gaps, 75))

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.4, 4.7))

    a1.plot(d["n"], d["rate"], color=NAVY, marker="o", ms=5, lw=2.1, zorder=4)
    a1.fill_between(d["n"], d["rate"], color=PALE, alpha=0.85, zorder=2)
    for n in (60, 90, 180, 360):
        rr = d.loc[d["n"] == n].iloc[0]
        a1.scatter([n], [rr["rate"]], s=66, color=ORANGE, zorder=6,
                   edgecolor="white", linewidth=1.5)
        a1.annotate(f"{rr['rate']:.2f}%", (n, rr["rate"]),
                    textcoords="offset points", xytext=(0, 12),
                    ha="center", fontsize=9, color=ORANGE, fontweight="bold")
    a1.set_xlabel("距首单天数（N）")
    a1.set_ylabel("N 天内复购率（%）")
    a1.set_title("不同窗口期的复购率", fontsize=11.5)
    a1.set_ylim(0, d["rate"].max() * 1.28)
    a1.set_xlim(-12, 375)
    a1.text(0.035, 0.90, "分母 = 观察期 ≥N 天的用户\n（动态分母，避免固定同期群偏差）",
            transform=a1.transAxes, fontsize=8, color=GRAY, va="top")

    bins = np.arange(0, 481, 20)
    cnt, edges = np.histogram(gaps, bins=bins)
    a2.hist(gaps, bins=bins, color=BLUE, edgecolor="white", linewidth=0.6, zorder=3)
    a2.set_xlabel("首单与第二单的间隔天数")
    a2.set_ylabel("复购用户数")
    a2.set_title(f"复购用户回流缓慢（n = {len(gaps):,}）", fontsize=11.5)
    a2.set_ylim(0, cnt.max() * 1.20)
    for pv, lab, cl in [(p50, "中位数", ORANGE), (p75, "P75", RED)]:
        a2.axvline(pv, color=cl, ls="--", lw=1.5, zorder=4)
        a2.text(pv + 6, a2.get_ylim()[1] * 0.90, f"{lab}\n{pv:.0f} 天",
                fontsize=8.6, color=cl, fontweight="bold", va="top")
    share30 = (gaps <= 30).mean() * 100
    a2.text(0.97, 0.55, f"仅 {share30:.0f}% 在 30 天内复购\n"
                        f"→ 以 30 天为周期的召回会错过多数用户",
            transform=a2.transAxes, ha="right", fontsize=8.4, color=NAVY)

    fig.suptitle("复购曲线（已剔除同日拆单）",
                 fontsize=13, fontweight="bold", color=NAVY, y=1.03)
    save(fig, "05_repurchase_curve.png",
         "主口径：首单后 N 天内、不同下单日发生第 2 次购买")


# ================================================================ 图 6
def fig06_cohort_heatmap(con):
    base = """
        WITH fe AS (
            SELECT c.customer_unique_id AS uid,
                   MIN(strftime(o.order_purchase_timestamp, '%Y-%m')) AS fm
            FROM orders_raw o JOIN cust_raw c USING (customer_id)
            WHERE o.order_status NOT IN ('canceled', 'unavailable')
            GROUP BY 1
        )
    """
    df = con.sql(base + """
        , coh AS (SELECT uid, fm FROM fe WHERE fm BETWEEN '2017-01' AND '2018-02'),
        o AS (SELECT DISTINCT customer_unique_id AS uid,
                     strftime(purchase_date, '%Y-%m') AS m FROM ol)
        SELECT coh.fm, o.m, COUNT(DISTINCT o.uid) AS users
        FROM coh JOIN o USING (uid) GROUP BY 1, 2
    """).df()
    size = con.sql(base + """
        SELECT fm, COUNT(*) n FROM fe WHERE fm BETWEEN '2017-01' AND '2018-02'
        GROUP BY 1 ORDER BY 1
    """).df()

    months = list(size["fm"])
    idx = {m: i for i, m in enumerate(months)}
    nvec = size["n"].to_numpy()

    def gap(fm, m):
        return (int(m[:4]) - int(fm[:4])) * 12 + (int(m[5:7]) - int(fm[5:7]))

    G = 7
    mat = np.full((len(months), G), np.nan)
    for _, r in df.iterrows():
        g = gap(r["fm"], r["m"])
        if 0 <= g < G:
            mat[idx[r["fm"]], g] = r["users"]
    rate = mat / nvec[:, None] * 100

    fig, ax = plt.subplots(figsize=(10.2, 6.2))
    fig.subplots_adjust(left=0.185, right=0.865, top=0.875, bottom=0.135)

    cmap = matplotlib.colors.LinearSegmentedColormap.from_list(
        "olist", ["#FFFFFF", "#DCE8F1", "#9DC0DA", "#5288B4", "#1B3A5C"])
    body = rate[:, 1:]
    vmax = np.nanmax(body)
    im = ax.imshow(body, cmap=cmap, aspect="auto", vmin=0, vmax=vmax,
                   origin="upper", extent=(0.5, G - 0.5, len(months) - 0.5, -0.5))

    ax.add_patch(Rectangle((-0.5, -0.5), 1, len(months), facecolor="#EFEFEF",
                           edgecolor="white", lw=1.4, zorder=3))
    for i in range(len(months)):
        ax.text(0, i, "100", ha="center", va="center", fontsize=7.6,
                color="#8C8C8C", zorder=4)

    ax.set_xticks(range(G))
    ax.set_xticklabels(["M+0", "M+1", "M+2", "M+3", "M+4", "M+5", "M+6"], fontsize=9)
    ax.set_yticks(range(len(months)))
    ax.set_yticklabels([f"{m}    n={n:,}" for m, n in zip(months, nvec)], fontsize=8.5)
    ax.set_xlabel("距首单月数")
    ax.grid(False)
    ax.set_xticks(np.arange(-0.5, G, 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(months), 1), minor=True)
    ax.grid(which="minor", color="white", lw=1.4)
    ax.tick_params(which="minor", length=0)
    for i in range(len(months)):
        for j in range(1, G):
            v = rate[i, j]
            if np.isnan(v):
                continue
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=7.2,
                    color="white" if im.norm(v) > 0.58 else "#3D3D3D")

    ax.set_title(f"月度同期群留存  ·  14 个同期群  ·  {nvec.sum():,} 名用户",
                 pad=12)
    cax = fig.add_axes([0.878, 0.30, 0.013, 0.40])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("占同期群比例（%，M+1 起）", fontsize=8.2)
    cb.ax.tick_params(labelsize=7.6)
    cb.outline.set_visible(False)
    save(fig, "06_cohort_retention.png",
         "同期群=全历史首个有效订单所在月 · M+0=100% 基线 · 加权 M+1=0.479%")


# ================================================================ 图 7
def fig07_segment_matrix(con):
    df = con.sql("""
        SELECT segment, r_tier, m_tier, COUNT(*) AS users,
               SUM(monetary) AS gmv, AVG(avg_review_score) AS review
        FROM ul GROUP BY 1, 2, 3 ORDER BY 1
    """).df()
    tot_u = df["users"].sum()
    tot_g = df["gmv"].sum()
    nick = {
        "R1_M3": ("冠军人群", "维持"),
        "R1_M2": ("新近中价值", "培育"),
        "R1_M1": ("新近低价值", "孵化"),
        "R2_M3": ("流失预警高价值", "挽回"),
        "R2_M2": ("需关注", "激活"),
        "R2_M1": ("降温低价值", "自动化"),
        "R3_M3": ("不可流失", "优先"),
        "R3_M2": ("休眠", "低触达"),
        "R3_M1": ("沉睡", "收尾"),
    }

    fig, ax = plt.subplots(figsize=(10.4, 6.8))
    vmax = df["gmv"].max() / tot_g
    for _, r in df.iterrows():
        cx = {"R1": 0, "R2": 1, "R3": 2}[r["r_tier"]]
        cy = {"M1": 0, "M2": 1, "M3": 2}[r["m_tier"]]
        share = r["gmv"] / tot_g
        t = min(share / (vmax * 1.05), 1.0)
        col = plt.cm.Blues(0.10 + 0.85 * t)
        hi = r["segment"] == "R3_M3"
        ax.add_patch(Rectangle((cx - 0.44, cy - 0.44), 0.88, 0.88,
                               facecolor=col,
                               edgecolor=RED if hi else "white",
                               linewidth=3.0 if hi else 2.4, zorder=3))
        tc = "white" if t > 0.42 else NAVY
        name, tag = nick[r["segment"]]
        ax.text(cx, cy + 0.245, name, ha="center", va="center", fontsize=10.2,
                fontweight="bold", color=tc, zorder=4)
        ax.text(cx, cy + 0.045, f"{r['users']:,} 人", ha="center", va="center",
                fontsize=8.4, color=tc, alpha=0.92, zorder=4)
        ax.text(cx, cy - 0.155, f"{share*100:.1f}%", ha="center", va="center",
                fontsize=19, fontweight="bold", color=tc, zorder=4)
        ax.text(cx, cy - 0.335, "占 GMV", ha="center", va="center",
                fontsize=7.6, color=tc, alpha=0.85, zorder=4)
        ax.text(cx, cy + 0.395, tag, ha="center", va="center", fontsize=7.4,
                color="white" if hi else (tc if t > 0.42 else GRAY),
                fontweight="bold", alpha=0.95, zorder=4,
                bbox=dict(boxstyle="round,pad=0.18", fc=RED, ec="none")
                if hi else None)

    ax.set_xlim(-0.58, 2.58)
    ax.set_ylim(-0.62, 2.62)
    ax.set_xticks([0, 1, 2])
    ax.set_xticklabels(["R1  ≤90 天\n活跃", "R2  91–180 天\n预警",
                        "R3  >180 天\n沉睡"], fontsize=9.6)
    ax.set_yticks([0, 1, 2])
    ax.set_yticklabels(["M1  低价值\n后 1/3", "M2  中价值",
                        "M3  高价值\n前 1/3"], fontsize=9.6)
    ax.set_xlabel("R 最近消费 — 距最近下单时间", fontsize=10)
    ax.set_ylabel("M 消费金额 — 累计消费", fontsize=10)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    ax.set_title("价值 × 风险矩阵：成交贡献的真实分布", pad=14)
    ax.text(0.5, -0.185,
            "色深 = GMV 占比   ·   仅 R3 就以 59.5% 的用户贡献 58.7% 的 GMV",
            transform=ax.transAxes, ha="center", fontsize=9, color=RED,
            fontweight="bold")
    save(fig, "07_segment_matrix.png", "94,707 名用户 · R=最近消费，M=消费金额（NTILE 3）")


# ================================================================ 图 8
def fig08_funnel(con):
    r = con.sql("""
        SELECT COUNT(*) AS created,
               SUM(CASE WHEN approved_ts  IS NOT NULL THEN 1 ELSE 0 END) AS approved,
               SUM(CASE WHEN carrier_ts   IS NOT NULL THEN 1 ELSE 0 END) AS shipped,
               SUM(CASE WHEN delivered_ts IS NOT NULL THEN 1 ELSE 0 END) AS delivered
        FROM ol
    """).fetchone()
    vals = list(r)
    labels = ["下单", "支付审核通过", "交予承运商", "已妥投"]
    fig, ax = plt.subplots(figsize=(9.4, 4.8))
    top = vals[0]
    for i, (lab, v) in enumerate(zip(labels, vals)):
        w = 0.30 + 0.70 * (v / top)
        left = (1 - w) / 2
        ax.add_patch(Rectangle((left, -i - 0.34), w, 0.68,
                               facecolor=plt.cm.Blues(0.82 - i * 0.13),
                               edgecolor="white", lw=1.8, zorder=3))
        ax.text(0.5, -i, f"{lab}      {v:,}", ha="center", va="center",
                fontsize=10.5, color="white", fontweight="bold", zorder=4)
        ax.text(0.5, -i - 0.44, f"占订单 {v/top*100:.2f}%", ha="center",
                va="top", fontsize=7.6, color=GRAY, zorder=4)
        if i:
            drop = vals[i - 1] - v
            ax.annotate(f"−{drop:,} 流失", xy=(0.885, -i + 0.5), fontsize=8.8,
                        color=RED, ha="left", va="center", fontweight="bold")
    ax.set_xlim(0, 1)
    ax.set_ylim(-4.05, 0.55)
    ax.axis("off")
    ax.set_title("订单履约漏斗 — 98.3% 的有效订单最终妥投", pad=12)
    ax.text(0.5, -3.80,
            "链路几乎无流失：问题在时效，而非丢件。下方缺口为时间戳缺失或未妥投订单。",
            ha="center", fontsize=8, color=GRAY)
    save(fig, "08_funnel.png", "1,707 单（1.74%）未妥投")


# ================================================================ 图 9
def fig09_delay_review(con):
    dist = con.sql("""
        SELECT CASE WHEN is_late THEN '迟到' ELSE '准时/提前' END AS grp,
               review_score AS s, COUNT(*) AS n
        FROM ol WHERE review_score IS NOT NULL AND is_late IS NOT NULL
        GROUP BY 1, 2
    """).df()
    piv = dist.pivot_table(index="s", columns="grp", values="n", fill_value=0)
    piv = piv.div(piv.sum(axis=0), axis=1) * 100

    bucket = con.sql("""
        SELECT CASE
                 WHEN delay_days <= 0 THEN '≤0'
                 WHEN delay_days <= 2 THEN '1–2'
                 WHEN delay_days <= 5 THEN '3–5'
                 WHEN delay_days <= 10 THEN '6–10'
                 ELSE '>10' END AS b,
               MIN(CASE WHEN delay_days <= 0 THEN 0 WHEN delay_days <= 2 THEN 1
                        WHEN delay_days <= 5 THEN 2 WHEN delay_days <= 10 THEN 3
                        ELSE 4 END) AS k,
               COUNT(*) AS n, AVG(review_score) AS avg_s
        FROM ol WHERE delay_days IS NOT NULL AND review_score IS NOT NULL
        GROUP BY 1 ORDER BY k
    """).df()

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.4, 4.8),
                                 gridspec_kw={"width_ratios": [1.05, 1]})
    order = ["准时/提前", "迟到"]
    scores = sorted(piv.index)
    shades = ["#F4DDE1", "#E7B0B9", "#D4808D", "#C25E6E", "#A83041"]
    bottom = np.zeros(2)
    for sc, sh in zip(scores, shades):
        v = np.array([piv.loc[sc, g] if g in piv.columns else 0 for g in order])
        a1.bar(order, v, bottom=bottom, color=sh, width=0.46,
               label=f"{sc} 分", zorder=3, edgecolor="white", lw=1.2)
        for i, (vi, bt) in enumerate(zip(v, bottom)):
            if vi > 6:
                a1.text(i, bt + vi / 2, f"{vi:.0f}%", ha="center", va="center",
                        fontsize=8.6, color="white" if sc >= 4 else NAVY,
                        fontweight="bold")
        bottom += v
    a1.set_ylim(0, 108)
    a1.set_ylabel("占有评价订单比例（%）")
    a1.set_title("评分构成：迟到 vs 准时", fontsize=11.5)
    a1.legend(title="", ncol=5, loc="upper center", bbox_to_anchor=(0.5, 1.005),
              fontsize=8, handlelength=1.1, columnspacing=0.9)
    a1.text(0.5, 0.60, "平均评分\n4.29  →  2.27", ha="center", va="center",
            fontsize=10, color=RED, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.35", fc="white", ec=RED, lw=1.0, alpha=0.9))

    a2.bar(bucket["b"], bucket["avg_s"], color=[BLUE] + [RED] * 4,
           width=0.58, zorder=3)
    a2.set_ylim(0, 5.4)
    a2.set_xlabel("相对承诺日期的延误天数")
    a2.set_ylabel("平均评分")
    a2.set_title("各延误档的评分损失", fontsize=11.5)
    for xx, v, n in zip(bucket["b"], bucket["avg_s"], bucket["n"]):
        a2.text(xx, v + 0.14, f"{v:.2f}", ha="center", fontsize=9.4,
                color=NAVY, fontweight="bold")
        a2.text(xx, 5.15, f"n={n:,}", ha="center", fontsize=7.0, color=GRAY)

    fig.suptitle("迟到显著拉低满意度 — 但对复购几乎无影响",
                 fontsize=12.5, fontweight="bold", color=NAVY, y=1.04)
    save(fig, "09_delay_vs_review.png",
         "is_late = 实际妥投日 > 预计妥投日（按天）")


# ================================================================ 图 10
def fig10_late_by_state(con):
    df = con.sql("""
        SELECT customer_state AS st, COUNT(*) AS judgeable,
               AVG(CASE WHEN is_late THEN 1.0 ELSE 0 END) * 100 AS rate
        FROM ol WHERE is_late IS NOT NULL
        GROUP BY 1 HAVING COUNT(*) >= 30 ORDER BY rate DESC
    """).df()
    nat = con.sql("""
        SELECT AVG(CASE WHEN is_late THEN 1.0 ELSE 0 END)*100
        FROM ol WHERE is_late IS NOT NULL
    """).fetchone()[0]

    top = pd.concat([df.head(8).assign(grp="worst"), df.tail(6).assign(grp="best")])
    fig, ax = plt.subplots(figsize=(9.6, 5.2))
    y = np.arange(len(top))[::-1]
    cols = [RED if g == "worst" else BLUE for g in top["grp"]]
    ax.barh(y, top["rate"], color=cols, height=0.64, zorder=3)
    ax.axvline(nat, color=GRAY, ls="--", lw=1.2, zorder=4)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{s}  (n={n:,})" for s, n in zip(top["st"], top["judgeable"])],
                       fontsize=8.8)
    ax.set_xlabel("迟到率（%）")
    ax.set_xlim(0, df["rate"].max() * 1.24)
    for yy, r in zip(y, top["rate"]):
        ax.text(r + df["rate"].max() * 0.012, yy, f"{r:.2f}%", va="center",
                fontsize=8.8, color=GRAY, fontweight="bold")
    ax.text(nat + 0.3, len(top) - 0.30, f"全国均值 {nat:.2f}%",
            fontsize=8.6, color=GRAY, fontweight="bold")
    ax.axhline(5.5, color=LGRAY, lw=1.0, ls=":")
    ax.text(df["rate"].max() * 1.20, 8.4, "迟到最重 8 州", fontsize=8.6,
            color=RED, ha="right", fontweight="bold")
    ax.text(df["rate"].max() * 1.20, 4.6, "迟到最轻 6 州", fontsize=8.6,
            color=BLUE, ha="right", fontweight="bold")
    ax.set_title("各州迟到率 — 相差 7.8 倍")
    save(fig, "10_late_rate_state.png",
         f"{len(df)} 个州（可判定订单 ≥30）· AL vs AM = 7.8 倍")


# ================================================================ main
def main():
    con = connect()
    print("Olist 阶段4 图表（中文版）")
    print(f"  输出 -> {FIG}")
    print()
    fig01_gmv_monthly(con)
    fig02_category(con)
    fig03_state(con)
    fig04_payment(con)
    fig05_repurchase(con)
    fig06_cohort_heatmap(con)
    fig07_segment_matrix(con)
    fig08_funnel(con)
    fig09_delay_review(con)
    fig10_late_by_state(con)
    print()
    files = sorted(f for f in os.listdir(FIG) if f.endswith(".png"))
    print(f"✅ 完成，共 {len(files)} 张")
    for f in files:
        print(f"   {f}  {os.path.getsize(os.path.join(FIG, f))/1024:.0f} KB")


if __name__ == "__main__":
    main()
