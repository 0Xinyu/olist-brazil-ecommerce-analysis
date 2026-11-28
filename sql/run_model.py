# -*- coding: utf-8 -*-
"""
run_model.py —— 建模层专用运行器（DuckDB）

与 run_sql.py 的区别（重要）：
    run_sql.py   只能执行【单条】语句（con.sql 的限制），用于临时验证查询
    run_model.py 支持【多语句】脚本：建表 → 落盘 → 打印校验，是建模层的正式入口

用法（先 cd 到 sql 目录）：
    python run_model.py 02_orders_clean.sql     # 跑单个建模脚本
    python run_model.py --all                   # 按依赖顺序跑全部建模脚本（推荐）
    python run_model.py --all --reset           # 先删旧库，从零重建
    python run_model.py --all --out ..\\output\\08_output_user.txt   # 同时写一份 UTF-8 留档

依赖顺序（下层只依赖上一层，不允许跨层取数）：
    02_orders_clean.sql  →  mart_orders_clean   清洗层   97,910 行
    03_order_level.sql   →  mart_order_level    第 1 层  97,910 行
    04_user_level.sql    →  mart_user_level     第 2 层  94,707 行
    05_rfm.sql           →  mart_user_rfm       第 3 层  94,707 行

产出：
    data/mart/olist.duckdb     持久库，三层表都在里面（下一层直接读上一层）
    data/mart/<表名>.csv       每层同时落一份 CSV，可直接打开看
    屏幕输出                   每个校验查询的结果，重定向即可当留档

留档示例（本人复跑时这么写）：
    cd C:\\Users\\Lenovo\\Desktop\\work\\sql
    python run_model.py --all --reset --out ..\\output\\08_output_user.txt

⚠️ 不要用 `>` 重定向：PowerShell 会把输出按 GBK 解码再写成 UTF-16，中文会乱码。
   用 --out 让脚本自己写 UTF-8，留档才能拿去做逐行 diff。

口径来源：lib/olist_config.py v1.0（本项目唯一口径事实源），禁止在 SQL 里另立口径。
"""
import sys
import os
import io

# 自动切换到装了 duckdb 的那个 Python（必须放在 import duckdb 之前，不要挪位）
sys.path.insert(0, r"C:\Users\Lenovo\Desktop\work\lib")
import auto_python; auto_python.ensure(["duckdb"])

import duckdb

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.normpath(os.path.join(BASE, "..", "data"))
MART_DIR = os.path.join(DATA_DIR, "mart")
DB_PATH = os.path.join(MART_DIR, "olist.duckdb")

# CSV 文件名 -> 视图名（与 run_sql.py 完全一致）
VIEWS = {
    "olist_orders_dataset.csv": "orders",
    "olist_customers_dataset.csv": "customers",
    "olist_order_items_dataset.csv": "order_items",
    "olist_order_payments_dataset.csv": "order_payments",
    "olist_order_reviews_dataset.csv": "order_reviews",
    "olist_products_dataset.csv": "products",
    "olist_sellers_dataset.csv": "sellers",
    "olist_geolocation_dataset.csv": "geolocation",
    "product_category_name_translation.csv": "category_translation",
}

# 建模脚本的固定执行顺序
ORDER = [
    "02_orders_clean.sql",
    "03_order_level.sql",
    "04_user_level.sql",
    "05_rfm.sql",
]

# 会返回结果集的语句动词
QUERY_VERBS = ("SELECT", "WITH", "PRAGMA", "SHOW", "DESCRIBE", "DESC",
               "SUMMARIZE", "PIVOT", "VALUES", "EXPLAIN")

LINE = "=" * 78


class Tee(object):
    """同时写屏幕和文件。

    ⚠️ 为什么需要它：PowerShell 5.1 的 `>` 重定向会先把 Python 输出的 UTF-8 字节
    按 [Console]::OutputEncoding（默认是 GBK/936）解码，再以 UTF-16LE 写文件，
    结果中文全变乱码、文件也成了 UTF-16。用 --out 让脚本自己用 UTF-8 写，
    可以彻底绕开这个坑。
    """

    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            try:
                st.write(s)
            except Exception:
                pass

    def flush(self):
        for st in self.streams:
            try:
                st.flush()
            except Exception:
                pass


def sec(title):
    print("\n" + LINE)
    print(" " + title)
    print(LINE)


def first_code_line(stmt):
    """取语句的第一个有效代码行（跳过注释与空行）。

    DuckDB 的 extract_statements 会把前导注释和语句绑在同一条 statement 里，
    所以判断动词必须先剥掉注释，否则会读到 '--' 而误判成 DDL。
    """
    for line in stmt.split("\n"):
        s = line.strip()
        if s and not s.startswith("--"):
            return s
    return ""


def head_of(stmt):
    """语句小标题 = 第一个有效代码行，截断到 70 字符"""
    return first_code_line(stmt)[:70] or "(空语句)"


def register_views(con):
    """把 data/ 下的 CSV 注册成视图。缺文件就跳过，不中断。"""
    ok = []
    for fname, view in VIEWS.items():
        p = os.path.join(DATA_DIR, fname).replace("\\", "/")
        if os.path.exists(p):
            con.execute(
                "CREATE OR REPLACE VIEW {} AS SELECT * FROM "
                "read_csv_auto('{}', header=true, sample_size=-1)".format(view, p)
            )
            ok.append(view)
        else:
            print("  ⚠️ 跳过（文件不存在）: " + fname)
    print("✅ 已注册视图: " + ", ".join(ok))
    return len(ok) > 0


def run_file(con, path):
    """执行一个建模脚本：逐条语句跑，SELECT 打印结果表，DDL 打印 OK"""
    name = os.path.basename(path)
    sec("建模脚本 " + name)
    raw = io.open(path, encoding="utf-8").read()
    raw = raw.replace("{{MART}}", MART_DIR.replace("\\", "/"))

    try:
        stmts = duckdb.extract_statements(raw)
    except Exception as e:
        print("❌ SQL 解析失败（语法错误）: " + str(e))
        return False

    for st in stmts:
        q = (st.query or "").strip()
        if not q:
            continue
        code = first_code_line(q)
        verb = (code.split()[0].upper() if code else "")
        head = head_of(q)
        try:
            if verb in QUERY_VERBS:
                df = con.sql(q).df()
                print("\n▸ " + head)
                print(df.to_string(index=False))
            else:
                con.execute(q)
                print("✔ " + head)
        except Exception as e:
            print("❌ 执行失败: " + head)
            print("   " + str(e).replace("\n", "\n   "))
            return False
    return True


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(1)

    # --out <路径>：把同样的输出用 UTF-8 直写一份文件（绕开 PowerShell 重定向的编码陷阱）
    out_path = None
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--out":
            if i + 1 >= len(args):
                print("❌ --out 后面要跟文件路径")
                sys.exit(1)
            out_path = args[i + 1]
            i += 2
            continue
        rest.append(a)
        i += 1
    args = rest

    if out_path:
        d = os.path.dirname(os.path.abspath(out_path))
        if d and not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        sys.stdout = Tee(sys.stdout, io.open(out_path, "w", encoding="utf-8"))

    do_all = "--all" in args
    do_reset = "--reset" in args
    files = [a for a in args if a.lower().endswith(".sql")]

    if do_all:
        files = ORDER
    elif not files:
        print(__doc__)
        sys.exit(1)

    os.makedirs(MART_DIR, exist_ok=True)

    if do_reset:
        for suffix in ("", ".wal"):
            p = DB_PATH + suffix
            if os.path.exists(p):
                os.remove(p)
                print("🗑  已删除旧库: " + p)

    sec("Olist 建模层 · DuckDB")
    print("数据库: " + DB_PATH)
    print("落盘目录: " + MART_DIR)
    print("口径源: lib\\olist_config.py v1.0（观察窗 2017-01-01 ~ 2018-08-31）")

    con = duckdb.connect(DB_PATH)
    if not register_views(con):
        print("❌ 没有任何 CSV 可注册，检查 data\\ 目录")
        sys.exit(1)

    failed = []
    for f in files:
        path = f if os.path.isabs(f) else os.path.join(BASE, f)
        if not os.path.exists(path):
            print("❌ 找不到脚本: " + path)
            failed.append(f)
            continue
        if not run_file(con, path):
            failed.append(f)
            break  # 依赖链断了，后面的不用跑

    con.close()

    sec("建模结果")
    if failed:
        print("⛔ 失败脚本: " + ", ".join(failed))
        print("   按依赖顺序重跑：python run_model.py --all")
        sys.exit(1)
    else:
        print("✅ 全部建模脚本执行完成")
        for f in files:
            print("   ✔ " + f)


if __name__ == "__main__":
    main()
