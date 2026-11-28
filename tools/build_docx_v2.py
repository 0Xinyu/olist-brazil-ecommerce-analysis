# -*- coding: utf-8 -*-
"""
build_docx_v2.py —— Olist 手册 md → docx 直接构建（用 python-docx，不走编辑器解析器）

为什么要换写法：
    旧脚本 build_docx.py 是把 markdown 切成小块，交给宿主的 markdown 解析器插入。
    那个解析器不忠实，连续踩了三次：
      ① 章节内容被打散后顺序错乱（§2.1 之后又冒出一个 1.3.1）
      ② 代码块整体被切散
      ③ 引用块里的表格渲染成裸竖线、代码块换行被吃掉、**加粗**符号漏到正文
    根因都在同一个不受控的解析器里，补丁打不完。

    本脚本直接用 python-docx 逐行解析 md 并落盘，所见即所得，无中间解析器。

用法：
    python build_docx_v2.py            # 构建
    python build_docx_v2.py --dry      # 只解析不落盘，打印结构统计
"""
import os, re, sys, shutil, subprocess

from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

PY = r"C:/Users/Lenovo/AppData/Local/Python/pythoncore-3.12-64/python.exe"
# 用法：python build_docx_v2.py [源md] [输出docx]  —— 不传参时用下方默认（整理版）
_ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
SRC = _ARGS[0] if len(_ARGS) > 0 else r"C:/Users/Lenovo/Desktop/work/01_定稿/Olist项目执行手册_精简版.md"
OUT = _ARGS[1] if len(_ARGS) > 1 else r"C:/Users/Lenovo/Desktop/work/01_定稿/Olist项目执行手册_精简版.docx"
MIRROR_DIR = r"C:/Users/Lenovo/WorkBuddy/2026-10-23-21-14-39/outputs"

BODY_FONT = "Microsoft YaHei"
MONO_FONT = "Consolas"
# 用法：加 --en 时用西文字体排版（英文版报告，避免用中文字体渲染英文）
if "--en" in sys.argv:
    BODY_FONT = "Calibri"
HEAD_COLOR = RGBColor(0x1F, 0x38, 0x64)
GREY = RGBColor(0x59, 0x59, 0x59)

INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|~~.+?~~|(?<![\*\w])\*[^*\n]+?\*(?!\w))")
SEP_ROW = re.compile(r"^\s*\|[\s:|-]+\|\s*$")


# ---------- 基础工具 ----------
def style_font(style, name, size, bold=False, color=None):
    f = style.font
    f.name = name
    f.size = Pt(size)
    f.bold = bold
    if color is not None:
        f.color.rgb = color
    # 中文字体必须单独设 eastAsia，否则 Word 里回退成宋体
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:eastAsia"), name)
    rf.set(qn("w:ascii"), name)
    rf.set(qn("w:hAnsi"), name)


def shade(cell_or_par, hex_fill):
    el = cell_or_par._tc if hasattr(cell_or_par, "_tc") else cell_or_par._p
    pr = el.get_or_add_tcPr() if hasattr(el, "get_or_add_tcPr") else el.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), hex_fill)
    pr.append(shd)


def add_runs(par, text, size=None, color=None, _bold=False, _strike=False, _italic=False):
    """解析行内标记： **加粗** / `代码` / ~~删除线~~ / *斜体*
    ⚠️ 三个必须处理的现实：
        ① 同一段被折成多行时 **加粗** 会跨行，整块一起解析才认得出；
        ② 标记可以嵌套（如 ~~**T9**~~），所以要递归，不能只剥一层；
        ③ 表格单元格里用了 <br>，不转换的话 Word 里会印出字面。"
        遇到换行统一用软回车，保住原文的换行观感。"""
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = text.replace("<b>", "**").replace("</b>", "**")
    for seg in INLINE.split(text):
        if not seg:
            continue
        if len(seg) > 4 and seg.startswith("**") and seg.endswith("**"):
            add_runs(par, seg[2:-2], size, color, True, _strike, _italic)
            continue
        if len(seg) > 4 and seg.startswith("~~") and seg.endswith("~~"):
            add_runs(par, seg[2:-2], size, color, _bold, True, _italic)
            continue
        if len(seg) > 2 and seg.startswith("*") and seg.endswith("*"):
            add_runs(par, seg[1:-1], size, color, _bold, _strike, True)
            continue
        if len(seg) > 2 and seg.startswith("`") and seg.endswith("`"):
            n0 = len(par.runs)
            add_runs(par, seg[1:-1], size or None, color, _bold, _strike, _italic)
            for r in par.runs[n0:]:          # 行内代码：递归回来再统一套等宽字体
                r.font.name = MONO_FONT
                r.font.size = Pt(9.5)
            continue
        # 孤立标记（在这段开、在下段合）配不上对，与其把星号印出来不如吃掉
        seg = seg.replace("**", "").replace("~~", "").replace("*", "")
        for k, piece in enumerate(seg.split("\n")):
            if k:
                par.add_run().add_break()
            r = par.add_run(piece)
            if _italic:
                r.italic = True
            if _bold:
                r.bold = True
            if _strike:
                r.font.strike = True
            if _bold:
                r.bold = True
            if _italic:
                r.italic = True
            if size:
                r.font.size = Pt(size)
            if color is not None:
                r.font.color.rgb = color


def new_para(doc, text, size=10.5, indent_cm=None, color=None, space_after=3):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.line_spacing = 1.15
    if indent_cm:
        pf.left_indent = Cm(indent_cm)
    add_runs(p, text, size=size, color=color)
    if size and not p.runs:
        p.add_run().font.size = Pt(size)
    return p


# ---------- 解析 ----------
def parse(md):
    """产出块列表： (kind, payload)"""
    lines = md.replace("\r\n", "\n").split("\n")
    blocks, i, n = [], 0, len(lines)
    while i < n:
        raw = lines[i]
        s = raw.strip()

        if s.startswith("```"):                      # 代码块
            i += 1
            code = []
            while i < n and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            blocks.append(("code", code))
            continue

        if s == "" :                                  # 空行
            i += 1
            continue

        if re.match(r"^\s*(---|\*\*\*|___)\s*$", s):  # 分隔线
            blocks.append(("hr", None))
            i += 1
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", raw)       # 标题
        if m:
            blocks.append(("h", (len(m.group(1)), m.group(2).strip())))
            i += 1
            continue

        # 引用块里的表格写成了 "> | a | b |"，先剥掉引用符再识别，
        # 否则会被当成普通引用文字，整张表在 Word 里变成一排裸竖线。
        b = re.sub(r"^\s*>\s?", "", raw)
        if b.strip().startswith("|") and i + 1 < n and SEP_ROW.match(re.sub(r"^\s*>\s?", "", lines[i + 1])):
            rows = [[c.strip() for c in b.strip().strip("|").split("|")]]
            i += 2
            while i < n:
                b2 = re.sub(r"^\s*>\s?", "", lines[i])
                if not b2.strip().startswith("|"):
                    break
                rows.append([c.strip() for c in b2.strip().strip("|").split("|")])
                i += 1
            blocks.append(("table", rows))
            continue

        # 引用块：连续 "> " 行合成一段（保留软回车），让跨行的 **加粗** 能被正确解析
        if raw.lstrip().startswith("> ") or raw.lstrip() == ">":
            buf = []
            while i < n and (lines[i].lstrip().startswith("> ") or lines[i].lstrip() == ">"):
                # ⚠️ 引用块里若嵌了表格，到这里必须停手让它走上面的表格分支，
                #    否则整张表会被当成引用文字吞掉（Word 里变成一排裸竖线）
                _b = re.sub(r"^\s*>\s?", "", lines[i])
                if buf and _b.strip().startswith("|"):
                    break
                buf.append(_b)
                i += 1
            blocks.append(("quote", "\n".join(buf)))
            continue

        if re.match(r"^\s*[-*+]\s+", raw):            # 无序列表
            items = []
            while i < n and re.match(r"^\s*[-*+]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*+]\s+", "", lines[i]))
                i += 1
            blocks.append(("ul", items))
            continue

        if re.match(r"^\s*\d+[\.)]\s+", raw):         # 有序列表
            items = []
            while i < n and re.match(r"^\s*\d+[\.)]\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+[\.)]\s+", "", lines[i]))
                i += 1
            blocks.append(("ol", items))
            continue

        blocks.append(("p", raw.strip()))             # 普通段落
        i += 1
    return blocks


# ---------- 构建 ----------
def build(blocks, title=None):
    doc = Document()

    style_font(doc.styles["Normal"], BODY_FONT, 10.5)
    for lv, sz in ((1, 16), (2, 13.5), (3, 11.5), (4, 11), (5, 10.5)):
        st = doc.styles["Heading %d" % lv]
        st.font.color.rgb = HEAD_COLOR
        style_font(st, BODY_FONT, sz, bold=True, color=HEAD_COLOR)

    if title:
        t = doc.add_paragraph()
        t.alignment = 1
        tr = t.add_run(title)
        tr.bold = True
        tr.font.size = Pt(20)
        tr.font.color.rgb = HEAD_COLOR
        tr.font.name = BODY_FONT
        tr._element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)

    n_table = 0
    for kind, payload in blocks:
        if kind == "h":
            if title and payload[1] == title:
                continue
            lv = min(payload[0], 5)
            # 标题里也可能带 **加粗** / ~~删除线~~，不能直接塞原始文本
            h = doc.add_heading(level=lv)
            h.text = ""
            add_runs(h, payload[1])
        elif kind == "p":
            new_para(doc, payload)
        elif kind == "quote":
            new_para(doc, payload, size=10, indent_cm=0.6, color=GREY, space_after=2)
        elif kind == "ul":
            for it in payload:
                p = doc.add_paragraph(style="List Bullet")
                p.paragraph_format.space_after = Pt(2)
                add_runs(p, it)
        elif kind == "ol":
            for it in payload:
                p = doc.add_paragraph(style="List Number")
                p.paragraph_format.space_after = Pt(2)
                add_runs(p, it)
        elif kind == "code":
            for line in payload:
                p = doc.add_paragraph()
                pf = p.paragraph_format
                pf.left_indent = Cm(0.5)
                pf.space_after = Pt(0)
                pf.line_spacing = 1.0
                r = p.add_run(line if line.strip() else " ")
                r.font.name = MONO_FONT
                r.font.size = Pt(9)
                r._element.rPr.rFonts.set(qn("w:eastAsia"), MONO_FONT)
        elif kind == "table":
            rows = payload
            ncol = max(len(r) for r in rows)
            tb = doc.add_table(rows=0, cols=ncol)
            try:
                tb.style = "Table Grid"
            except Exception:
                pass
            for ri, row in enumerate(rows):
                cells = tb.add_row().cells
                for ci in range(ncol):
                    txt = row[ci] if ci < len(row) else ""
                    cell = cells[ci]
                    cell.text = ""
                    p = cell.paragraphs[0]
                    p.paragraph_format.space_after = Pt(1)
                    add_runs(p, txt)
                    if ri == 0:
                        for r in p.runs:
                            r.bold = True
                        shade(cell, "E8EDF7")
                if ri == 0:
                    n_table += 1
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        elif kind == "hr":
            pass
    return doc, n_table


def main():
    md = open(SRC, encoding="utf-8").read()
    blocks = parse(md)
    title = None
    for k, p in blocks[:3]:
        if k == "h" and p[0] == 1:
            title = p[1]
            break

    kinds = {}
    for k, _ in blocks:
        kinds[k] = kinds.get(k, 0) + 1
    print("块统计:", kinds)
    print("标题:", title)

    if "--dry" in sys.argv:
        # 泄漏自检：md 里还有哪些引用块内表格
        print("\n[m泄漏自检] md 中以 '> |' 开头的行数:",
              sum(1 for l in md.split("\n") if l.startswith("> |")))
        return

    # 释放可能被宿主占用的预览实例
    CWD = ("D:/LenovoSoftstore/Install/WorkBuddy/resources/app.asar.unpacked/"
           "resources/plugins/workbuddy-builtin/skills/workbuddy-local-office-edit")
    HOST_FID = "452b4ac1-6788-457d-bbad-92f99bcaa019"
    try:
        subprocess.run([PY, "edsdk.py", "call", "close_file", "--json",
                        '{"file_id": "%s", "force": true}' % HOST_FID],
                       cwd=CWD, capture_output=True, timeout=30)
        print("已释放预览实例")
    except Exception as e:
        print("释放预览实例跳过:", e)

    doc, n_table = build(blocks, title)
    doc.save(OUT)
    print("已保存:", OUT)
    print("表格数:", n_table)

    if MIRROR_DIR and os.path.isdir(MIRROR_DIR):
        shutil.copy2(OUT, os.path.join(MIRROR_DIR, os.path.basename(OUT)))
        shutil.copy2(SRC, os.path.join(MIRROR_DIR, os.path.basename(SRC)))
        print("副本已同步 ->", MIRROR_DIR)


if __name__ == "__main__":
    main()
