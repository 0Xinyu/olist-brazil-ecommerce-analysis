# -*- coding: utf-8 -*-
"""
Olist 阶段 4 · 图表生成（Stage 4 charts）
================================================================
数据源：
  data/mart/mart_order_level.csv   第 1 层订单级宽表（97,910 行，C1–C4 已 PASS）
  data/mart/mart_user_rfm.csv      第 3 层用户分析表（94,707 行，C5–C8 已 PASS）
  data/*.csv                       品类 Top10 与「全历史首单」需回原始表
输出：
  output/figs/*.png                200 dpi，全部英文标签，可直接进报告 / 作品集
口径：
  观察窗 2017-01-01 ~ 2018-08-31；有效单 = status ∉ (canceled, unavailable)
  主口径复购 = 首单后 90 天内有第 2 个不同下单日（剔同日拆单）
运行：
  cd C:\\Users\\Lenovo\\Desktop\\work
  python tools\\make_charts.py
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
FIG = os.path.join(BASE, "output", "figs")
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
    "font.family": "DejaVu Sans",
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

FOOT = ("Source: Olist Brazilian E-Commerce Public Dataset (Kaggle)  ·  "
        "window 2017-01-01 to 2018-08-31  ·  valid orders only")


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
    ax.bar(x, df["gmv"], color=BLUE, width=0.68, label="GMV (R$)", zorder=3)
    ax.set_xticks(x)
    ax.set_xticklabels(df["m"], rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("GMV (R$)")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v/1e6:.1f}M"))
    ax.set_ylim(0, df["gmv"].max() * 1.20)

    ax2 = ax.twinx()
    ax2.plot(x, df["orders"], color=ORANGE, marker="o", ms=3.2, lw=1.6,
             label="Orders", zorder=4)
    ax2.set_ylabel("Orders", color=ORANGE)
    ax2.tick_params(axis="y", colors=ORANGE)
    ax2.grid(False)
    ax2.set_ylim(0, df["orders"].max() * 1.16)

    bf = list(df["m"]).index("2017-11")
    ax.annotate(f"Black Friday\n2017-11 · R$ {df['gmv'].iloc[bf]/1e6:.2f}M",
                xy=(bf, df["gmv"].iloc[bf] * 0.99),
                xytext=(bf - 4.4, df["gmv"].max() * 1.02),
                fontsize=8.5, color=RED, fontweight="bold", ha="center",
                arrowprops=dict(arrowstyle="->", color=RED, lw=1.2,
                                connectionstyle="arc3,rad=-0.15"))
    last = len(df) - 1
    ax.set_title("Monthly GMV and order volume")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", ncol=2)
    save(fig, "01_gmv_monthly.png", "bars = GMV, line = orders")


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
    ax.set_yticklabels([c.replace("_", " ").title() for c in top["cat"]], fontsize=9)
    ax.set_xlabel("GMV (R$)")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v/1e6:.1f}M"))
    ax.set_xlim(0, top["gmv"].max() * 1.26)
    for yy, g, s in zip(y, top["gmv"], top["share"]):
        ax.text(g + top["gmv"].max() * 0.015, yy, f"{s*100:.1f}%", va="center",
                fontsize=8.6, color=GRAY)
    ax.set_title("Top 10 product categories by GMV")
    ax.text(0.985, 0.03, f"Top 10 = {top['gmv'].sum()/tot*100:.1f}% of total  ·  "
                         f"all {len(df)} categories = R$ {tot/1e6:.2f}M",
            transform=ax.transAxes, ha="right", fontsize=8.2, color=NAVY)
    save(fig, "02_category_top10.png", f"{len(df)} categories, price excl. freight")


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
    ax.set_yticklabels(list(top["st"]) + ["Other 17"], fontsize=9.5)
    ax.set_xlabel("GMV (R$)")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v/1e6:.1f}M"))
    ax.set_xlim(0, top["gmv"].max() * 1.20)
    for yy, g in zip(list(y) + [-1], list(top["gmv"]) + [other]):
        ax.text(g + top["gmv"].max() * 0.012, yy, f"{g/tot*100:.1f}%", va="center",
                fontsize=8.6, color=GRAY if yy >= 0 else "#8A8A8A")
    ax.axhline(-0.5, color=LGRAY, lw=0.8, ls=":")
    ax.set_title("GMV concentration by customer state")
    ax.text(0.985, 0.05, f"SP alone = {top['gmv'].iloc[0]/tot*100:.1f}%  ·  "
                         f"Top 10 = {top['gmv'].sum()/tot*100:.1f}%",
            transform=ax.transAxes, ha="right", fontsize=8.6, color=NAVY)
    save(fig, "03_state_gmv.png", "27 states, price excl. freight")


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
    labels = {"credit_card": "Credit card", "boleto": "Boleto",
              "voucher": "Voucher", "debit_card": "Debit card"}
    y = np.arange(len(pay))[::-1]
    cols = [NAVY, BLUE, LBLUE, LGRAY]
    a1.barh(y, pay["n"], color=cols[:len(pay)], height=0.62, zorder=3)
    a1.set_yticks(y)
    a1.set_yticklabels([labels.get(t, t) for t in pay["t"]], fontsize=9)
    a1.set_xlabel("Orders")
    a1.xaxis.set_major_formatter(FuncFormatter(thousands))
    a1.set_xlim(0, pay["n"].max() * 1.32)
    for yy, n in zip(y, pay["n"]):
        a1.text(n + pay["n"].max() * 0.02, yy, f"{n/tot*100:.1f}%", va="center",
                fontsize=9.2, color=GRAY, fontweight="bold")
    a1.set_title("Payment method mix", fontsize=11)

    k = inst[(inst["k"] >= 1) & (inst["k"] <= 12)]
    n_full = int(k.loc[k["k"] == 1, "n"].iloc[0])
    avg_all = float(con.sql("SELECT AVG(installments) FROM ol WHERE installments IS NOT NULL").fetchone()[0])
    bars = a2.bar(k["k"], k["n"], color=BLUE, width=0.68, zorder=3)
    bars[0].set_color(NAVY)
    a2.set_xlabel("Installments")
    a2.set_ylabel("Orders")
    a2.set_xticks(range(1, 13))
    a2.yaxis.set_major_formatter(FuncFormatter(thousands))
    for xx, nn in zip(k["k"], k["n"]):
        a2.text(xx, nn + k["n"].max() * 0.022, f"{nn/tot*100:.1f}", ha="center",
                fontsize=7.6, color=GRAY)
    a2.set_ylim(0, k["n"].max() * 1.14)
    a2.set_title("Installment adoption (1 = pay in full)", fontsize=11)
    a2.text(0.97, 0.72, f"paid in full = {n_full/tot*100:.1f}%\n"
                        f"avg installments = {avg_all:.2f}",
            transform=a2.transAxes, ha="right", fontsize=8.6, color=NAVY)

    fig.suptitle("How customers pay: method and installment behaviour",
                 fontsize=13, fontweight="bold", color=NAVY, y=1.03)
    save(fig, "04_payment_mix.png", "main payment type per order, labels in % of orders")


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
    a1.set_xlabel("Days since first order (N)")
    a1.set_ylabel("Repurchase rate within N days (%)")
    a1.set_title("Repurchase rate by window length", fontsize=11.5)
    a1.set_ylim(0, d["rate"].max() * 1.28)
    a1.set_xlim(-12, 375)
    a1.text(0.035, 0.90, "denominator = users with ≥N days of observation\n"
                         "(dynamic denominator, no fixed-cohort bias)",
            transform=a1.transAxes, fontsize=8, color=GRAY, va="top")

    bins = np.arange(0, 481, 20)
    cnt, edges = np.histogram(gaps, bins=bins)
    a2.hist(gaps, bins=bins, color=BLUE, edgecolor="white", linewidth=0.6, zorder=3)
    a2.set_xlabel("Days between 1st and 2nd purchase")
    a2.set_ylabel("Repeat buyers")
    a2.set_title(f"Repeat buyers arrive slowly (n = {len(gaps):,})", fontsize=11.5)
    a2.set_ylim(0, cnt.max() * 1.20)
    for pv, lab, cl in [(p50, "median", ORANGE), (p75, "P75", RED)]:
        a2.axvline(pv, color=cl, ls="--", lw=1.5, zorder=4)
        a2.text(pv + 6, a2.get_ylim()[1] * 0.90, f"{lab}\n{pv:.0f} d",
                fontsize=8.6, color=cl, fontweight="bold", va="top")
    share30 = (gaps <= 30).mean() * 100
    a2.text(0.97, 0.55, f"only {share30:.0f}% return within 30 days\n"
                        f"→ a 30-day win-back cadence wastes most of them",
            transform=a2.transAxes, ha="right", fontsize=8.4, color=NAVY)

    fig.suptitle("Repurchase curve: same-day split orders excluded",
                 fontsize=13, fontweight="bold", color=NAVY, y=1.03)
    save(fig, "05_repurchase_curve.png",
         "main definition: 2nd purchase on a different day, within N days")


# ================================================================ 图 6
def fig06_cohort_heatmap(con):
    # cohort = 全历史「有效单」首单月，与手册 §3.7.1 的 56,337 逐月一致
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

    # M+0 = 定义上的 100% 基线，单独灰列，不参与色阶
    ax.add_patch(Rectangle((-0.5, -0.5), 1, len(months), facecolor="#EFEFEF",
                           edgecolor="white", lw=1.4, zorder=3))
    for i in range(len(months)):
        ax.text(0, i, "100", ha="center", va="center", fontsize=7.6,
                color="#8C8C8C", zorder=4)

    ax.set_xticks(range(G))
    ax.set_xticklabels(["M+0", "M+1", "M+2", "M+3", "M+4", "M+5", "M+6"], fontsize=9)
    ax.set_yticks(range(len(months)))
    ax.set_yticklabels([f"{m}    n={n:,}" for m, n in zip(months, nvec)], fontsize=8.5)
    ax.set_xlabel("Months since first order")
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

    ax.set_title(f"Monthly cohort retention  ·  14 cohorts  ·  {nvec.sum():,} users",
                 pad=12)
    cax = fig.add_axes([0.878, 0.30, 0.013, 0.40])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("% of cohort (M+1 onward)", fontsize=8.2)
    cb.ax.tick_params(labelsize=7.6)
    cb.outline.set_visible(False)
    save(fig, "06_cohort_retention.png",
         "cohort = month of first valid order ever · M+0 = 100% basis · "
         "weighted M+1 = 0.479%")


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
        "R1_M3": ("Champions", "keep"),
        "R1_M2": ("Recent mid-value", "grow"),
        "R1_M1": ("Recent low-value", "nurture"),
        "R2_M3": ("At-risk high-value", "win back"),
        "R2_M2": ("Need attention", "reactivate"),
        "R2_M1": ("Cooling low-value", "automate"),
        "R3_M3": ("Cannot lose them", "PRIORITY"),
        "R3_M2": ("Hibernating", "low-touch"),
        "R3_M1": ("Dormant", "sunset"),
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
        ax.text(cx, cy + 0.045, f"{r['users']:,} users", ha="center", va="center",
                fontsize=8.4, color=tc, alpha=0.92, zorder=4)
        ax.text(cx, cy - 0.155, f"{share*100:.1f}%", ha="center", va="center",
                fontsize=19, fontweight="bold", color=tc, zorder=4)
        ax.text(cx, cy - 0.335, "of GMV", ha="center", va="center",
                fontsize=7.6, color=tc, alpha=0.85, zorder=4)
        ax.text(cx, cy + 0.395, tag.upper(), ha="center", va="center", fontsize=6.8,
                color="white" if hi else (tc if t > 0.42 else GRAY),
                fontweight="bold", alpha=0.95, zorder=4,
                bbox=dict(boxstyle="round,pad=0.18", fc=RED, ec="none")
                if hi else None)

    ax.set_xlim(-0.58, 2.58)
    ax.set_ylim(-0.62, 2.62)
    ax.set_xticks([0, 1, 2])
    ax.set_xticklabels(["R1  ≤ 90 days\nactive", "R2  91–180 days\nwarning",
                        "R3  > 180 days\ndormant"], fontsize=9.6)
    ax.set_yticks([0, 1, 2])
    ax.set_yticklabels(["M1  low value\nbottom third", "M2  mid value",
                        "M3  high value\ntop third"], fontsize=9.6)
    ax.set_xlabel("Recency — time since last order", fontsize=10)
    ax.set_ylabel("Monetary — lifetime spend", fontsize=10)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    ax.set_title("Value × risk matrix: where the money actually sits", pad=14)
    ax.text(0.5, -0.185,
            "shade = GMV share   ·   R3 alone holds 58.7% of GMV on 59.5% of customers",
            transform=ax.transAxes, ha="center", fontsize=9, color=RED,
            fontweight="bold")
    save(fig, "07_segment_matrix.png", "94,707 users · R = recency, M = monetary (NTILE 3)")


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
    labels = ["Order placed", "Payment approved", "Handed to carrier", "Delivered"]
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
        ax.text(0.5, -i - 0.44, f"{v/top*100:.2f}% of orders", ha="center",
                va="top", fontsize=7.6, color=GRAY, zorder=4)
        if i:
            drop = vals[i - 1] - v
            ax.annotate(f"−{drop:,} lost", xy=(0.885, -i + 0.5), fontsize=8.8,
                        color=RED, ha="left", va="center", fontweight="bold")
    ax.set_xlim(0, 1)
    ax.set_ylim(-4.05, 0.55)
    ax.axis("off")
    ax.set_title("Order lifecycle — 98.3% of valid orders reach delivery", pad=12)
    ax.text(0.5, -3.80,
            "Almost nothing drops out: the failure mode is lateness, not attrition. "
            "Drops below are unrecorded timestamps or undelivered parcels.",
            ha="center", fontsize=8, color=GRAY)
    save(fig, "08_funnel.png", "1,707 orders (1.74%) never reached delivered")


# ================================================================ 图 9
def fig09_delay_review(con):
    dist = con.sql("""
        SELECT CASE WHEN is_late THEN 'Late' ELSE 'On time / early' END AS grp,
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
    order = ["On time / early", "Late"]
    scores = sorted(piv.index)
    shades = ["#F4DDE1", "#E7B0B9", "#D4808D", "#C25E6E", "#A83041"]
    bottom = np.zeros(2)
    for sc, sh in zip(scores, shades):
        v = np.array([piv.loc[sc, g] if g in piv.columns else 0 for g in order])
        a1.bar(order, v, bottom=bottom, color=sh, width=0.46,
               label=f"score {sc}", zorder=3, edgecolor="white", lw=1.2)
        for i, (vi, bt) in enumerate(zip(v, bottom)):
            if vi > 6:
                a1.text(i, bt + vi / 2, f"{vi:.0f}%", ha="center", va="center",
                        fontsize=8.6, color="white" if sc >= 4 else NAVY,
                        fontweight="bold")
        bottom += v
    a1.set_ylim(0, 108)
    a1.set_ylabel("Share of reviewed orders (%)")
    a1.set_title("Review score mix: late vs on time", fontsize=11.5)
    a1.legend(title="", ncol=5, loc="upper center", bbox_to_anchor=(0.5, 1.005),
              fontsize=8, handlelength=1.1, columnspacing=0.9)
    a1.text(0.5, 0.60, "mean score\n4.29  →  2.27", ha="center", va="center",
            fontsize=10, color=RED, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.35", fc="white", ec=RED, lw=1.0, alpha=0.9))

    a2.bar(bucket["b"], bucket["avg_s"], color=[BLUE] + [RED] * 4,
           width=0.58, zorder=3)
    a2.set_ylim(0, 5.4)
    a2.set_xlabel("Delay vs promised date (days)")
    a2.set_ylabel("Average review score")
    a2.set_title("Each delay band costs score", fontsize=11.5)
    for xx, v, n in zip(bucket["b"], bucket["avg_s"], bucket["n"]):
        a2.text(xx, v + 0.14, f"{v:.2f}", ha="center", fontsize=9.4,
                color=NAVY, fontweight="bold")
        a2.text(xx, 5.15, f"n={n:,}", ha="center", fontsize=7.0, color=GRAY)

    fig.suptitle("Late delivery wrecks satisfaction — but barely moves repurchase",
                 fontsize=12.5, fontweight="bold", color=NAVY, y=1.04)
    save(fig, "09_delay_vs_review.png",
         "is_late = delivered_customer_date > estimated_delivery_date (day granularity)")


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
    ax.set_xlabel("Late delivery rate (%)")
    ax.set_xlim(0, df["rate"].max() * 1.24)
    for yy, r in zip(y, top["rate"]):
        ax.text(r + df["rate"].max() * 0.012, yy, f"{r:.2f}%", va="center",
                fontsize=8.8, color=GRAY, fontweight="bold")
    ax.text(nat + 0.3, len(top) - 0.30, f"national avg {nat:.2f}%",
            fontsize=8.6, color=GRAY, fontweight="bold")
    ax.axhline(5.5, color=LGRAY, lw=1.0, ls=":")
    ax.text(df["rate"].max() * 1.20, 8.4, "8 hardest states", fontsize=8.6,
            color=RED, ha="right", fontweight="bold")
    ax.text(df["rate"].max() * 1.20, 4.6, "6 easiest states", fontsize=8.6,
            color=BLUE, ha="right", fontweight="bold")
    ax.set_title("Late delivery rate by state — a 7.8× spread")
    save(fig, "10_late_rate_state.png",
         f"{len(df)} states with ≥30 judgeable orders · AL vs AM = 7.8×")


# ================================================================ main
def main():
    con = connect()
    print("Olist Stage-4 charts")
    print(f"  output -> {FIG}")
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
