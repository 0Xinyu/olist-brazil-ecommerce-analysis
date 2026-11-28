# -*- coding: utf-8 -*-
"""
run_sql.py —— 执行 .sql 文件的运行器（DuckDB 引擎）

⚠️ 不要写成 `python xxx.sql`：.sql 不是 Python 源码，Python 解释器会报
   SyntaxError: invalid character ... 。SQL 文件必须交给 SQL 引擎执行。

用法：
    python run_sql.py 03_verify_1106.sql
    python run_sql.py 03_verify_1106.sql --csv        # 额外导出结果为 CSV

工作原理：
    自动把 data/ 下的 Olist CSV 注册为同名视图（orders / customers /
    order_items / order_payments / order_reviews / products / sellers /
    product_category_name_translation），所以 .sql 文件里可以直接写
    FROM orders，不用管文件路径，也不用先建库导表。
"""
import sys
import os

# 自动切换到装了 duckdb 的那个 Python（放在最前面，不要挪位）
sys.path.insert(0, r"C:\Users\Lenovo\Desktop\work\lib")
import auto_python; auto_python.ensure(["duckdb"])

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
DATA_DIR = os.path.normpath(DATA_DIR)

# CSV 文件名 -> 视图名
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


def main():
    import duckdb

    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    sql_path = sys.argv[1]
    to_csv = "--csv" in sys.argv

    if not os.path.exists(sql_path):
        print(f"❌ 找不到文件: {sql_path}")
        sys.exit(1)

    con = duckdb.connect()

    # 注册视图
    registered = []
    for fname, view in VIEWS.items():
        p = os.path.join(DATA_DIR, fname).replace("\\", "/")
        if os.path.exists(p):
            con.execute(
                f"CREATE OR REPLACE VIEW {view} AS "
                f"SELECT * FROM read_csv_auto('{p}', header=true, sample_size=-1)"
            )
            registered.append(view)
        else:
            print(f"  ⚠️ 跳过（文件不存在）: {fname}")

    print(f"✅ 已注册视图: {', '.join(registered)}")
    print(f"📄 执行: {os.path.basename(sql_path)}\n")

    sql = open(sql_path, encoding="utf-8").read()
    try:
        rel = con.sql(sql)
    except Exception as e:
        print(f"❌ SQL 执行失败: {e}")
        sys.exit(1)

    print(rel)

    if to_csv:
        name = os.path.splitext(os.path.basename(sql_path))[0]
        out = os.path.join(os.path.dirname(os.path.abspath(sql_path)), f"{name}_result.csv")
        rel.df().to_csv(out, index=False, encoding="utf-8-sig")
        print(f"\n📝 结果已导出: {out}")


if __name__ == "__main__":
    main()
