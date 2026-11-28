# Olist 巴西电商 · 用户价值分析与分层运营方案设计

> 基于 Kaggle 公开数据集 **Brazilian E-Commerce Public Dataset by Olist** 的个人分析项目。
> 完成用户价值（R×M）分层、复购与履约分析，并据此设计一套分层召回与体验修复的运营方案。
> **状态：数据分析已完成；运营方案为设计稿，未实际执行，无活动效果数据。**

---

## 一、这个项目解决什么问题

Olist 是巴西的中小商家聚合平台。这份数据覆盖 2016–09 至 2018–10 的约 10 万笔订单。本项目回答三个业务问题：

1. **平台的用户价值分布长什么样？** 谁是高价值用户，价值由什么驱动？
2. **复购和履约的真实关系是什么？** 改善物流能不能带来复购提升？
3. **如果要做用户运营，钱该花在哪、怎么衡量？** 给出可执行的分层动作与实验设计。

---

## 二、核心数字速览

| 指标 | 数值 | 口径 |
|---|---|---|
| 有效订单 | **97,910 单**（已送达 96,203，98.3%） | 窗内 2017-01 ~ 2018-08，剔除 canceled / unavailable |
| 唯一用户 | **94,707 人** | 主键 `customer_unique_id`，非 `customer_id` |
| 成交额 GMV | **R$ 13,181,027.13** | 已送达单 · 商品净额（Σprice，不含运费）；全有效单 R$ 13,449,529.68 见脚注 |
| 复购率（主口径） | **1.31%** | 首购后 90 天内、剔除同日拆单，分母限可观测满 90 天的 76,878 人（1,005 人复购） |
| 复购率（粗口径） | 3.04% | 20 个月内任意第二单（2,875 / 94,707），仅作对外横向对比，不作结论 |
| 高价值沉默用户 R3_M3 | **18,614 人（19.7%）**，贡献 **41.41% GMV**，人均 R$ 299.2 | R > 180 天 且 M 高档 |
| 迟到单评分 | **2.27** vs 准时单 **4.29**（p ≈ 0） | 评分差异显著 |
| 延迟 → 复购 | **不显著**：logit OR 0.922（p = 0.589）、Cox HR 0.896（p = 0.331） | 控制客单价、分期、评分、州、品类、cohort |
| 复购者跨卖家比例 | **62.59%**（629 / 1,005）买了别的卖家 | 留存动作更适合在平台层统筹 |

> 所有数字的窗口、分母、是否剔拆单都必须成对说明，详见 [docs/metrics.md](docs/metrics.md)。

---

## 三、仓库结构

```
.
├── README.md                  ← 你正在看的文件
├── dashboard.html             可交互看板（开启 GitHub Pages 后可在线访问，见 §七）
├── sql/                       数据建模（DuckDB）：清洗 → 订单层 → 用户层 → R×M 分层
│   ├── 02_orders_clean.sql    清洗层：状态过滤 + 窗口截断      （97,910 行）
│   ├── 03_order_level.sql     订单级宽表 + 金额对账           （97,910 行）
│   ├── 04_user_level.sql      用户级宽表：R / F / M / 评分 / 延迟（94,707 行）
│   ├── 05_rfm.sql             R×M 九格分层 + 复购标记          （94,707 行）
│   ├── run_model.py           建模层运行器（推荐入口，--all 一键重建）
│   └── run_sql.py             单条 SQL 临时验证器
├── tools/                     分析与出图脚本（Python）
│   ├── 09_segment_stats.py    分层统计
│   ├── 10_cross_seller_check.py  复购者跨卖家比例校验
│   ├── make_charts.py         生成 10 张图表
│   ├── build_docx_v2.py       由 md 生成 Word 报告
│   └── build_ops_compilation.py  生成 09 系列运营方案合集
├── lib/
│   ├── olist_config.py        口径唯一事实源（窗口、主键、常量）
│   └── auto_python.py         自动切换到装有依赖的解释器
├── 01_定稿/                   最终交付文档（md 可在线阅读，docx 可下载）
│   ├── 07_分析报告_CN.md / .docx    中文分析报告
│   ├── 07_分析报告_EN.md / .docx    English report
│   ├── 06_实验方案.md / .docx        A/B 实验方案（W1 预实验 → 全格）
│   ├── 09_*.md                       分层运营方案 8 章（SOP / 触达 / 预算 / 复盘 / RACI …）
│   ├── Olist分层运营方案_09系列合集.docx
│   └── Olist项目执行手册_精简版.md / .docx
├── output/
│   ├── figs/                  10 张分析图表（PNG）
│   └── dashboard.html         看板生成源；根目录 dashboard.html 已把图片路径改为 output/figs/ 以适配 GitHub Pages
└── docs/
    ├── metrics.md             指标口径与边界说明
    └── validation.md          复现验证记录（C1–C8 校验）
```

---

## 四、关键发现

1. **价值由客单价驱动，而非活跃度。** 三个 M 档人均 R$ 34.9 / 89.4 / 301.8，档间 2.6 倍与 3.4 倍；同一 M 档内三个 R 格的人均差距不到 3%。R3_M3 的 GMV 占比高（41.4%）是因为人多（18,614）且人均高，**不能据此认为"沉默"本身带来更高价值**。

2. **复购率对口径极度敏感。** 同一批人：不修正右删失 2.08% → 修正后 2.32% → 再剔同日拆单 **1.31%**。因此任何复购数字都必须同时报出窗口、分母、是否剔拆单。粗口径 3.04% 仅用于对外横向对比，绝不当结论。

3. **复购样本绝对量小，结论只作方向判断。** 有二购 2,875 人；剔拆单后 2,054 人；90 天主口径事件仅 1,005 人；模型伪 R² = 0.0042。不做分群强归因。

4. **履约改善显著提升评分，但不显著提升复购。** 迟到单评分 2.27 vs 准时 4.29（p ≈ 0）；但延迟对复购的 logit（p = 0.589）与 Cox（p = 0.331）检验均不显著。**履约项目应按迟到率与评分验收，不承诺复购提升。**

5. **留存动作应在平台层，而非单卖家。** 62.59% 的复购者购买了别的卖家，仅扶持单个卖家的留存作用有限，适合在平台层统筹（免运费门槛、跨品类推荐、平台级爆款清单）。

6. **不能做因果推断。** 数据是历史快照，无法做实验；报告中不写"延迟导致流失"。win-back 只提供实验**方案**，不提供实验结果。

---

## 五、运营方案（仅设计，未执行）

针对 R3_M3「沉睡高价值」18,614 人设计召回实验：

- **分波推进**：先做 W1 预实验（6,305 人，MDE 1.17pp），达标后进入 W2 + W3（12,309 人），全格每臂 9,307 人（MDE 0.65pp）。
- **主指标**：触达后 90 天内复购；**护栏**：退订率、投诉率、单次触达成本 ≤ R$ 0.39、州构成偏移 < 2pp。
- **成本上限 R$ 0.39 / 次触达**：由 MDE 反推的**设计阈值**，不是实测 ROI；一张 R$ 20 券约为上限的 51 倍，因此主渠道用 EDM / 站内信，券仅用于打开过邮件或已加购的高意向子集。
- **先服务补救，再谈优惠**：对买过两次但不满意的用户，先修复 1–2 星体验，不发放无差别大额券。

> 完整方案见 `01_定稿/09_*.md`（8 章）与 `06_实验方案.md`。所有目标值（如 2.95% → 3.5%）均为**设计值·需校准**，非实测结果。

---

## 六、如何复现

### 1. 获取数据
从 Kaggle 下载 [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)，把 9 个 CSV 放进 `data/` 目录（原始数据不纳入本仓库，约 200MB+）。

### 2. 环境
- Python 3.12，依赖：`duckdb`、`pandas`、`numpy`、`matplotlib`、`python-docx`
- `lib/auto_python.py` 会在启动时自动切换到装有依赖的解释器

### 3. 重建数仓（一键）
```bash
cd sql
python run_model.py --all --reset
```
按依赖顺序执行 `02 → 03 → 04 → 05`，产出 `data/mart/olist.duckdb` 及各层 CSV，并自动打印 C1–C8 校验结果。

### 4. 跑分析与出图
```bash
python tools/09_segment_stats.py      # 分层统计
python tools/10_cross_seller_check.py # 跨卖家复购校验
python tools/make_charts.py           # 生成 output/figs/ 下 10 张图
```

### 5. 核对结果
跑完后对照 [docs/validation.md](docs/validation.md) 的 C1–C8 检查项：行数应为 97,910 / 94,707，复购四件套应为 76,878 / 1,005 / 2,054 / 2,875。任何一项对不上都说明口径漂移，须停下来排查。

---

## 七、文档索引

| 你想找什么 | 去哪里 |
|---|---|
| 完整中文分析报告 | [01_定稿/07_分析报告_CN.md](01_定稿/07_分析报告_CN.md) |
| English report | [01_定稿/07_分析报告_EN.md](01_定稿/07_分析报告_EN.md) |
| 指标口径与边界 | [docs/metrics.md](docs/metrics.md) |
| 复现验证记录（C1–C8） | [docs/validation.md](docs/validation.md) |
| A/B 实验方案 | [01_定稿/06_实验方案.md](01_定稿/06_实验方案.md) |
| 分层运营方案 8 章 | `01_定稿/09-1_*` ~ `09-8_*.md` |
| 执行手册（口径红线 / 跑数规范） | [01_定稿/Olist项目执行手册_精简版.md](01_定稿/Olist项目执行手册_精简版.md) |
| 可交互看板 | 在线：<https://0xinyu.github.io/olist-brazil-ecommerce-analysis/dashboard.html>（需在仓库 **Settings → Pages** 开启后生效）；本地文件：[dashboard.html](dashboard.html) |

---

## 八、AI 使用声明

- 本项目在**代码生成、SQL 编写、文档初稿**阶段使用了 AI 辅助（大语言模型）。
- **口径定义、数字核对、统计判断、结论取舍均由本人完成**：所有关键数字均与 `lib/olist_config.py` 的常量及报告逐行核对一致；C1–C8 校验与复购四件套由本人复跑确认。
- AI 给出的结论凡与数据不符之处，均以数据为准并已修正（例如：撤回了"按 obs_days ≥ 180 逐人过滤"的建议，改为按 cohort 月份筛选；剔除了用窗内 M 解释复购的循环论证）。
- 本仓库不包含任何 AI 对话记录。

---

## 九、诚实说明

- **运营方案未执行**：`09_*` 系列与 `06_实验方案` 为设计稿，没有活动上线，没有效果数据。所有目标值与成本推导均标注【设计值·需校准】。
- **不能做因果推断**：数据为历史快照，"延迟 → 复购"经检验不显著，报告中不做因果断言。
- **数据不在仓库内**：原始数据需自行从 Kaggle 下载；本仓库只含代码、文档、图表与看板。
- **不含个人简历与联系方式**：简历文件未纳入本仓库。

---

## 十、许可

数据版权归 Olist 与 Kaggle 数据集作者所有（CC BY-NC-SA 4.0，详见 Kaggle 数据集页面）。本仓库中的代码与文档为个人学习项目，仅供学习与求职展示使用。

---

## English Abstract

This is a personal analysis project on the **Brazilian E-Commerce Public Dataset by Olist** (≈100k orders, 2016–2018). It segments customers by an **R×M grid** (frequency is excluded — 96.96% of customers bought only once), analyzes repurchase and fulfillment, and designs a win-back / experience-repair operations plan.

**Headline numbers:** 97,910 valid orders / 94,707 unique customers / GMV R$ 13.18M (delivered, net of freight); **main repurchase rate 1.31%** (90-day, same-day split orders excluded, n = 76,878); the **R3_M3 "dormant high-value"** segment has 18,614 people (19.7%) contributing 41.4% of GMV at R$ 299.2 per capita.

**Key honest caveats:** value is driven by order value, not activity; improving logistics raises review scores (2.27 vs 4.29) but does **not** significantly raise repurchase (logit p = 0.589, Cox p = 0.331); 62.6% of repeat buyers switch sellers, so retention levers belong at the platform level. The operations plan is **design-only — never executed, no campaign results**. See `01_定稿/07_分析报告_EN.md` for the full English report.
