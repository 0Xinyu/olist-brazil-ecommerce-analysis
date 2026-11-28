# -*- coding: utf-8 -*-
"""auto_python.py —— 自动切换到装了依赖的那个 Python

这个文件是干什么的
------------------
这台电脑里装了好几个 Python。命令行里敲 `python` 时打开的通常不是装了
pandas / duckdb 的那个，所以直接 `python run_sql.py` 会报：

    ModuleNotFoundError: No module named 'duckdb'

解决办法有两种：
  1. 每次都写一长串解释器的完整路径
  2. 让脚本自己检查，缺依赖就换解释器重新运行  ← 本文件做的事

怎么用
------
把这两行放在每个脚本的**最前面**（要在 import pandas 之前）：

    import sys
    sys.path.insert(0, r'C:\\Users\\Lenovo\\Desktop\\work\\lib')
    import auto_python; auto_python.ensure()

如果只想检查部分依赖，比如这个脚本只用 duckdb：

    import auto_python; auto_python.ensure(["duckdb"])
"""

import os
import sys
import subprocess

# 备选解释器：从上往下找，第一个能 import 全部依赖的就用它
CANDIDATES = [
    r"C:\Users\Lenovo\AppData\Local\Python\pythoncore-3.12-64\python.exe",
]

# 默认认为项目需要的包（可以在调用时用参数改）
NEEDED = ["pandas", "duckdb"]

# 环境变量标记：防止切换失败时反复重启成死循环
FLAG = "OLIST_AUTO_PY"


def _can_import(py, modules):
    """试一下 py 这个解释器能不能 import 指定的包"""
    if not os.path.exists(py):
        return False
    code = ";".join("import " + m for m in modules)
    r = subprocess.run([py, "-c", code], capture_output=True)
    return r.returncode == 0


def ensure(needed=None):
    """检查依赖。缺了就用正确的解释器重新运行当前脚本。"""
    modules = needed or NEEDED

    # 当前解释器缺哪几个？
    missing = []
    for m in modules:
        try:
            __import__(m)
        except ImportError:
            missing.append(m)

    if not missing:
        return  # 一切正常，继续往下跑

    # 已经切换过一次还缺 → 别再试了，直接把原因和方法说清楚
    if os.environ.get(FLAG):
        print("❌ 换了解释器之后仍然缺少依赖：" + ", ".join(missing))
        print("   请手动执行下面这行安装：")
        print(r'   "C:\Users\Lenovo\AppData\Local\Python\pythoncore-3.12-64\python.exe"'
              + " -m pip install " + " ".join(missing))
        sys.exit(1)

    script = os.path.abspath(sys.argv[0])
    # flush=True：不加的话提示信息会排到子进程输出之后，看起来像错乱
    print("当前 Python 缺少依赖：" + ", ".join(missing), flush=True)
    print("   当前解释器：" + sys.executable, flush=True)

    for py in CANDIDATES:
        if os.path.abspath(py) == os.path.abspath(sys.executable):
            continue  # 跳过自己，不然会无限循环
        if _can_import(py, modules):
            print("自动切换到正确的 Python 重新运行：\n   " + py + "\n")
            env = dict(os.environ)
            env[FLAG] = "1"
            sys.exit(subprocess.call([py, script] + sys.argv[1:], env=env))

    print("❌ 没找到装了这些包的 Python：" + ", ".join(missing))
    print("   请改成用完整路径运行：")
    print(r'   "C:\Users\Lenovo\AppData\Local\Python\pythoncore-3.12-64\python.exe" ' + script)
    sys.exit(1)
