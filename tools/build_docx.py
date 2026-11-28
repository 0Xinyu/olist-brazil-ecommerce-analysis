# -*- coding: utf-8 -*-
"""
build_docx.py —— ⛔ 已于 2026-10-30 废弃，请改用 build_docx_v2.py

废弃原因：本脚本把 markdown 切块后交给宿主的解析器插入，该解析器不忠实渲染，
连续踩了四件事：章节顺序错乱、代码块被切散、引用块里的表格变成裸竖线、
代码块换行被吃掉 + **加粗** 符号漏进正文。
替代方案：build_docx_v2.py 用 python-docx 直接落盘，无中间解析器，所见即所得。
本文件保留仅为留档，不要再用。
"""

用法：
    python build_docx.py

流程：
    1. 读 outputs/Olist项目执行手册_整理版.md
    2. 切块（每块 ≤2200 字符，表格行不被拆散）到临时目录 parts_tmp/
    3. 链式插入 Word（用返回的 position，不是 last_edit_index）
    4. 保存为 outputs/Olist项目执行手册_整理版.docx
    5. 删除 parts_tmp/ 与日志

⚠️ 三个踩过的坑：
    ① 插入位置必须链式用返回 JSON 里的 "position"，用 "last_edit_index" 会错位
    ② 单次插入体积不能太大（>2200 字符容易失败），所以要切块
    ③ 保存前若目标 docx 正被宿主预览占用会失败，需先 close 预览实例
"""
import subprocess, os, re, json, time, shutil, sys

PY = r"C:/Users/Lenovo/AppData/Local/Python/pythoncore-3.12-64/python.exe"
CWD = r"D:/LenovoSoftstore/Install/WorkBuddy/resources/app.asar.unpacked/resources/plugins/workbuddy-builtin/skills/workbuddy-local-office-edit"
ROOT = r"C:/Users/Lenovo/WorkBuddy/2026-10-23-21-14-39"
# ⚠️ 2026-10-28：手册唯一正品在 Desktop\work\，workspace outputs 下只是同步副本。
#    此前 SRC 指向副本，导致构建出来的 docx 是旧版 —— 现统一指向正品。
SRC  = r"C:/Users/Lenovo/Desktop/work/03_归档_旧版本/Olist项目执行手册_整理版.md"
OUT  = r"C:/Users/Lenovo/Desktop/work/03_归档_旧版本/Olist项目执行手册_整理版.docx"
# 构建完成后同步副本到此处（保持两处一致，避免再次用错）
MIRROR_DIR = r"C:/Users/Lenovo/WorkBuddy/2026-10-23-21-14-39/outputs"
PARTS = os.path.join(ROOT, "parts_tmp")
LOG = os.path.join(ROOT, "build_log.txt")
FID = "olist_build"
MAX = 2200
# 宿主预览实例（保存失败时释放）；如换会话需更新为当前 active_document 的 file_id
HOST_FID = "452b4ac1-6788-457d-bbad-92f99bcaa019"


def call(tool, payload):
    p = subprocess.run([PY, "edsdk.py", "call", tool, "--json", json.dumps(payload, ensure_ascii=False)],
                       capture_output=True, text=True, cwd=CWD, encoding="utf-8", errors="replace")
    return p.stdout + p.stderr


def get_pos(out):
    m = re.search(r'"position"\s*:\s*(\d+)', out)
    return int(m.group(1)) if m else None


def split_md():
    """返回块内容列表（不落盘成百上千个小文件，避免清理时触发批量删除保护）"""
    src = open(SRC, encoding="utf-8").read()
    lines = src.split("\n")

    def is_head(l):
        return bool(re.match(r"^#{1,6} ", l))

    # ⚠️ 关键：代码块里的 `# 注释` 不能被当成 markdown 标题，
    #    否则 Python 代码块会在注释行处被切断，后续标题会被吞掉。
    segs, cur, in_code = [], [], False
    for l in lines:
        if l.strip().startswith("```"):
            in_code = not in_code
        if is_head(l) and not in_code:
            if cur: segs.append(cur); cur = []
            cur.append(l)
        else:
            cur.append(l)
    if cur: segs.append(cur)

    def split_big(seg):
        # ⚠️ 2026-10-29 二次修复：**含代码块的段即使总长不超 MAX 也必须细分**。
        #    旧写法对「<= MAX 的段」直接整段返回，导致 1.3.1 那块（1810 字符，内含
        #    六条大表格 + 2.1 的代码块）被整块交给解析器，结果块内顺序被打散 ——
        #    Word 里出现「2.1 之后又冒出一个 1.3.1」的乱序。
        has_code = any(l.strip().startswith("```") for l in seg)
        if len("\n".join(seg)) <= MAX and not has_code:
            return [seg]
        out, buf, blk, size = [], [], [], 0
        in_code = False

        def flush():
            nonlocal buf, blk, size
            if buf or blk:
                out.append(buf + blk)
                buf, blk, size = [], [], 0

        for l in seg:
            is_fence = l.strip().startswith("```")
            is_tbl = l.strip().startswith("|")
            if is_fence:
                # 代码块整体单独成块：只在「打开前」切断前文，
                # 闭合后再收口 —— 闭合时不能再 flush，否则会把未闭合的块切散
                if not in_code:
                    flush()
                buf.append(l)
                in_code = not in_code
                size += len(l) + 1
                if not in_code:
                    flush()
                continue
            if in_code:
                buf.append(l); size += len(l) + 1
                continue
            if is_tbl:
                if blk and size + len(l) + 1 > MAX:
                    flush()
                blk.append(l); size += len(l) + 1
                continue
            if blk:
                buf += blk; blk = []
            if size + len(l) + 1 > MAX:
                flush()
            buf.append(l); size += len(l) + 1
        flush()
        return out

    parts = []
    for s in segs:
        parts += split_big(s)
    parts = [t for t in ("\n".join(p).strip() for p in parts) if t]

    # 相邻小块合并（总长不超 MAX 就并入）：
    # 1) 减少插入次数；
    # 2) 让标题尽量落在块内部而不是块首 —— 块首标题紧跟前一块的代码围栏时会被解析器吞掉
    def fenced(s):
        return "```" in s

    merged = []
    for p in parts:
        # 代码块单独成块后，这里不能再把它合并回去，否则前面白切
        if (merged and not fenced(p) and not fenced(merged[-1])
                and len(merged[-1]) + len(p) + 1 <= MAX):
            merged[-1] = merged[-1] + "\n" + p
        else:
            merged.append(p)
    return merged


def main():
    dry = "--dry" in sys.argv
    parts = split_md()
    if dry:
        # 预检：确认代码块围栏在每个块内都是配对的，且标题没被吞
        print(f"共 {len(parts)} 块，最大 {max(len(p) for p in parts)} 字符\n")
        bad = 0
        for i, p in enumerate(parts):
            fences = sum(1 for l in p.split("\n") if l.strip().startswith("```"))
            heads = [l for l in p.split("\n")[:1] if l.startswith("#")]
            flag = ""
            if fences % 2:
                bad += 1; flag = "  ❌ 代码块围栏奇数（跨块断开）"
            print(f"[{i:02d}] {len(p):5d} 字符  围栏{fences}  {heads[0][:46] if heads else '(无标题)'}{flag}")
        print(f"\n❌ 有问题的块: {bad}")
        # 标题完整性
        want = ["4.6.1", "4.6.2", "4.6.3", "4.6.4", "4.6.5", "4.6.6", "4.6.7"]
        joined = "\n".join(parts)
        print("\n=== 关键标题是否在切分结果中 ===")
        for w in want:
            print(("  ✅" if f"#### {w}" in joined else "  ❌") + f"  {w}")

        # ⚠️ 解析器已知 bug：代码块围栏 ``` 结束后紧接的标题会被吞掉
        src = open(SRC, encoding="utf-8").read().split("\n")
        in_code, pending, risky = False, False, []
        for i, l in enumerate(src):
            if l.strip().startswith("```"):
                if in_code: pending = True
                in_code = not in_code
                continue
            if pending:
                if l.strip() == "": continue
                if re.match(r"^#{1,6} ", l): risky.append((i + 1, l))
                pending = False
        print(f"\n=== ⚠️ 代码块结束后紧接标题（会被吞）: {len(risky)} 处 ===")
        for ln, l in risky:
            print(f"  行{ln}: {l[:60]}   ← 需在 ``` 与标题之间加一句普通文字")
        return

    log = open(LOG, "w", encoding="utf-8")
    print(f"切分 {len(parts)} 块，源文件 {len(open(SRC, encoding='utf-8').read())} 字符", file=log); log.flush()

    # 复用同一个临时文件，全程只覆盖不删除
    os.makedirs(PARTS, exist_ok=True)
    CHUNK = os.path.join(PARTS, "chunk.md").replace("\\", "/")

    try: call("close_file", {"file_id": FID, "force": True})
    except Exception: pass
    # ⚠️ 关键：先释放宿主预览实例，否则它会把磁盘上的旧版写回，覆盖本次构建结果
    print("release host:", call("close_file", {"file_id": HOST_FID, "force": True})[:120], file=log); log.flush()
    print(call("create_doc", {"file_id": FID})[:200], file=log); log.flush()

    idx, ok, fail = 0, 0, 0
    for i, t in enumerate(parts):
        # 前一块若以代码块围栏结尾，紧接着的标题会被解析器吞掉 —— 加一个空行隔断
        open(CHUNK, "w", encoding="utf-8").write("\n" + t)
        # 每次重新定位真实末尾：长序列下靠返回值累计会漂移，导致标题被吞
        lp = call("doc_get_last_operable_pos", {"file_id": FID})
        pm = re.search(r'"position"\s*:\s*(\d+)', lp)
        if pm: idx = int(pm.group(1))
        out = call("doc_insert_markdown", {"file_id": FID, "idx": idx, "markdown": "file://" + CHUNK})
        if '"ok": false' in out or "failed" in out.lower():
            time.sleep(0.3)
            out = call("doc_insert_markdown", {"file_id": FID, "idx": idx, "markdown": "file://" + CHUNK})
        if '"ok": false' in out or "failed" in out.lower():
            fail += 1
            print(f"FAIL chunk {i} at {idx}\n  " + out[:300], file=log); log.flush()
            continue
        new = get_pos(out)
        if new: idx = new
        ok += 1
        print(f"OK chunk {i} -> {new}", file=log); log.flush()

    print(f"\n=== ok={ok} fail={fail} ===", file=log); log.flush()

    res = call("save_file", {"file_id": FID, "file_path": OUT})
    if "error" in res.lower() or "saved" not in res.lower():
        print("first save failed, releasing host instance and retrying...", file=log); log.flush()
        call("close_file", {"file_id": HOST_FID, "force": True})
        time.sleep(1)
        res = call("save_file", {"file_id": FID, "file_path": OUT})
    print("SAVE:", res[:400], file=log)
    log.close()

    import shutil as _sh
    try:
        _sh.copy2(SRC, os.path.join(MIRROR_DIR, os.path.basename(SRC)))
        _sh.copy2(OUT, os.path.join(MIRROR_DIR, os.path.basename(OUT)))
        print("MIRROR: 已同步 md/docx 副本到 workspace outputs", file=open(LOG, "a", encoding="utf-8"))
    except Exception as e:
        print(f"MIRROR 同步失败（不影响主产物）：{e}", file=open(LOG, "a", encoding="utf-8"))

    # 不做自动清理：批量删除会触发安全策略拦截（>50 文件需人工确认）
    print(f"\n⚠️ 临时文件保留在 {PARTS}（仅 chunk.md 一个，下次运行会覆盖）")
    print("done")


if __name__ == "__main__":
    main()
