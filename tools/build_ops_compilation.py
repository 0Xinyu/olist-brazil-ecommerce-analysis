# -*- coding: utf-8 -*-
"""
build_ops_compilation.py —— 把 09 系列 9 份 md 合成一份面试可交付的 Word 合集

设计取舍：
  ① 复用 build_docx_v2.py 的 md 解析器（行内标记、表格、引用块都经过实战验证），
     只重写"装配"这一段，避免两套解析逻辑日后跑偏。
  ② 每章单独分页；每章原 H1 降级为「第 N 章　原标题」。
  ③ 9 份文档开头都有一段完全相同的「事实基线」引用块。合集在扉页统一声明一次，
     各章不再重复 9 遍；被移除的原文在扉页完整保留，不做改写。
  ④ 目录为静态列表（不插 TOC 域），避免面试官打开时遇到"是否更新目录"的弹窗。

用法：
    py -3.12 tools/build_ops_compilation.py
"""
import importlib.util
import os
import re
import sys

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.dirname(HERE)
SRC_DIR = os.path.join(WORK, "01_定稿")
OUT = os.path.join(SRC_DIR, "Olist分层运营方案_09系列合集.docx")

# 顺序即章节顺序
DOCS = [
    ("09_运营推进规划.md",        "运营推进规划",        "运营层要补什么、按三期怎么排、先做哪一件"),
    ("09-1_用户分层运营执行表.md", "用户分层运营执行表",   "9 个格子的人群包规则、触发时点与验收指标，可直接派工"),
    ("09-2_运营埋点设计.md",      "运营埋点设计",        "5 张待补表的结构、字段口径与校验规则"),
    ("09-3_客户运营SOP.md",      "客户运营 SOP",        "3 份可派工 SOP：触发 → 责任人 → 超时 → 留痕"),
    ("09-4_触达日历与文案矩阵.md", "触达日历与文案矩阵",   "7 个触达时点的排期与 6 套文案示意稿"),
    ("09-5_预算与经济性复核.md",   "预算与经济性复核",     "预算 70/25/5/0 的复算与 R$0.39 触达成本上限推导"),
    ("09-6_运营复盘模板.md",      "运营复盘模板",        "D0/D7/D30/D90/D97 五层读数点与空白回填表"),
    ("09-6b_placeholder",        "",                  ""),
    ("09-7_运营协同RACI.md",     "运营协同 RACI",       "8 个角色 × 35 个动作的责任归口，验收指标不重叠"),
    ("09-8_二期数据需求.md",      "二期数据需求与实验路线图", "3 组数据需求、补数顺序与 E1–E6 路线图"),
]
DOCS = [d for d in DOCS if d[1]]

CN_NUM = "一二三四五六七八九十"

# 统一扉页基线声明（原文照录 09_运营推进规划.md 开头那段，不重写）
BASELINE = (
    "本项目的运营部分只做规划，不做执行，也没有执行后的数据反馈。数据停在 2018-08-31 的历史快照，"
    "无法真实触达用户、不会产生活动效果。因此：所有触达时点 / 渠道 / 内容 / 排除规则都是设计稿，"
    "不是已发生动作；所有目标值中的箭头（如 2.95% → 3.5%、4.23 → 4.35、+0.65pp）只表示规划方向，"
    "均为【设计值·需校准】，不写成实测提升；所有「可得性 / 需补埋点」标注只说明未来补齐数据后才能计算，"
    "当前无执行数据。"
)


def load_parser():
    path = os.path.join(HERE, "build_docx_v2.py")
    spec = importlib.util.spec_from_file_location("bd2", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------- 页面元素 ----------
def set_cell_border_none(table):
    tbl = table._tbl
    tblPr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement("w:%s" % edge)
        el.set(qn("w:val"), "none")
        el.set(qn("w:sz"), "0")
        borders.append(el)
    tblPr.append(borders)


def add_field(par, instr):
    r = par.add_run()
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = instr
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "end")
    r._r.append(f1); r._r.append(it); r._r.append(f2)
    return r


def setup_page(doc, header_text):
    sec = doc.sections[0]
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(1.9)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(2.2)

    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hp.add_run(header_text)
    hr.font.size = Pt(8.5)
    hr.font.color.rgb = RGBColor(0x8C, 0x8C, 0x8C)
    hr.font.name = "Microsoft YaHei"
    hr._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = fp.add_run("— ")
    add_field(fp, "PAGE")
    r2 = fp.add_run(" —")
    for r in (r1, r2):
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor(0x8C, 0x8C, 0x8C)


def cover(doc, m):
    for _ in range(2):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Olist 电商用户分层运营方案")
    r.bold = True; r.font.size = Pt(26); r.font.color.rgb = m.HEAD_COLOR
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    r = p.add_run("09 系列设计稿合集 · 共 9 篇")
    r.font.size = Pt(13); r.font.color.rgb = RGBColor(0x40, 0x40, 0x40)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    r = p.add_run("人群包 · 埋点 · SOP · 触达日历 · 预算复核 · 复盘模板 · RACI · 数据需求")
    r.font.size = Pt(10); r.font.color.rgb = RGBColor(0x70, 0x70, 0x70)

    # 分隔线
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(13)
    pPr = p._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single"); bottom.set(qn("w:sz"), "8")
    bottom.set(qn("w:space"), "1"); bottom.set(qn("w:color"), "1F3864")
    pbdr.append(bottom); pPr.append(pbdr)

    # 基线声明框
    doc.add_paragraph().paragraph_format.space_after = Pt(6)
    p = doc.add_paragraph()
    r = p.add_run("全篇事实基线")
    r.bold = True; r.font.size = Pt(10.5); r.font.color.rgb = m.HEAD_COLOR
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    m.new_para(doc, BASELINE, size=9.5, color=RGBColor(0x59, 0x59, 0x59), space_after=4)
    m.new_para(doc, "本声明摘自各篇开头，合集统一声明一次，9 篇全篇适用。各章保留「文档性质」说明。",
               size=9, color=RGBColor(0x8C, 0x8C, 0x8C), space_after=6)

    # 目录
    p = doc.add_paragraph()
    r = p.add_run("目录")
    r.bold = True; r.font.size = Pt(12); r.font.color.rgb = m.HEAD_COLOR
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    tb = doc.add_table(rows=0, cols=3)
    tb.autofit = False
    widths = (Cm(1.6), Cm(4.9), Cm(9.7))
    for i, (_, name, desc) in enumerate(DOCS):
        cells = tb.add_row().cells
        for ci, w in enumerate(widths):
            cells[ci].width = w
        vals = ["第%s章" % CN_NUM[i], name, desc]
        for ci, v in enumerate(vals):
            cell = cells[ci]
            cell.text = ""
            par = cell.paragraphs[0]
            par.paragraph_format.space_after = Pt(2)
            rr = par.add_run(v)
            rr.font.size = Pt(9.5)
            if ci == 0:
                rr.bold = True
                rr.font.color.rgb = m.HEAD_COLOR
            elif ci == 1:
                rr.bold = True
            else:
                rr.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
    set_cell_border_none(tb)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    rr = p.add_run("阅读建议：先看第一章（做什么、按什么顺序），再按岗位关注点跳读——"
                   "执行岗看第二、三、四章；管理岗看第六、七、八章；数据岗看第三、九章。")
    rr.font.size = Pt(9)
    rr.font.color.rgb = RGBColor(0x70, 0x70, 0x70)


def split_quote(payload):
    """引用块里，基线段 与 文档性质段 被一个空行隔开，但解析时并成了同一块。
    这里按空行切回段落，只丢掉基线那段，其余原样保留。"""
    paras, cur = [], []
    for ln in payload.split("\n"):
        if ln.strip() == "":
            if cur:
                paras.append("\n".join(cur))
                cur = []
        else:
            cur.append(ln)
    if cur:
        paras.append("\n".join(cur))
    out = []
    for p in paras:
        plain = re.sub(r"[*_`\s]", "", p)
        if plain.startswith("⚠️事实基线") or plain.startswith("⚠事实基线"):
            continue
        out.append(p)
    return out


def build_chapter(doc, m, blocks, idx, ch_title):
    for kind, payload in blocks:
        if kind == "h":
            lv, text = payload
            if lv == 1:
                h = doc.add_heading(level=1)
                h.text = ""
                r = h.add_run("第%s章　%s" % (CN_NUM[idx], re.sub(r"\*\*", "", ch_title)))
                r.bold = True
                r.font.size = Pt(17)
                r.font.color.rgb = m.HEAD_COLOR
                r.font.name = "Microsoft YaHei"
                r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
                h.paragraph_format.space_before = Pt(2)
                h.paragraph_format.space_after = Pt(8)
                # 用段落级分页，不用 doc.add_page_break()：后者在上一章正好排到页底时会多出一张空白页
                h.paragraph_format.page_break_before = True
                continue
            lv2 = min(max(lv, 2), 5)
            h = doc.add_heading(level=lv2)
            h.text = ""
            m.add_runs(h, text)
        elif kind == "p":
            m.new_para(doc, payload)
        elif kind == "quote":
            for seg in split_quote(payload):
                m.new_para(doc, seg, size=9.5, indent_cm=0.6,
                           color=RGBColor(0x59, 0x59, 0x59), space_after=2)
        elif kind == "ul":
            for it in payload:
                p = doc.add_paragraph(style="List Bullet")
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.left_indent = Cm(0.75)
                m.add_runs(p, it)
        elif kind == "ol":
            for it in payload:
                p = doc.add_paragraph(style="List Number")
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.left_indent = Cm(0.75)
                m.add_runs(p, it)
        elif kind == "code":
            for line in payload:
                p = doc.add_paragraph()
                pf = p.paragraph_format
                pf.left_indent = Cm(0.5)
                pf.space_after = Pt(0)
                pf.line_spacing = 1.0
                r = p.add_run(line if line.strip() else " ")
                r.font.name = m.MONO_FONT
                r.font.size = Pt(8.5)
                r._element.rPr.rFonts.set(qn("w:eastAsia"), m.MONO_FONT)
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
                    par = cell.paragraphs[0]
                    par.paragraph_format.space_after = Pt(1)
                    m.add_runs(par, txt)
                    if ri == 0:
                        for rr in par.runs:
                            rr.bold = True
                        m.shade(cell, "E8EDF7")
            doc.add_paragraph().paragraph_format.space_after = Pt(2)


def main():
    m = load_parser()

    doc = Document()
    m.style_font(doc.styles["Normal"], m.BODY_FONT, 10.5)
    for lv, sz in ((1, 17), (2, 13.5), (3, 11.5), (4, 11), (5, 10.5)):
        st = doc.styles["Heading %d" % lv]
        m.style_font(st, m.BODY_FONT, sz, bold=True, color=m.HEAD_COLOR)

    setup_page(doc, "Olist 电商用户分层运营方案 · 09 系列设计稿")
    cover(doc, m)

    total = 0
    for i, (fn, _, _) in enumerate(DOCS):
        path = os.path.join(SRC_DIR, fn)
        md = open(path, encoding="utf-8").read()
        blocks = m.parse(md)
        ch_title = ""
        for k, p in blocks:
            if k == "h" and p[0] == 1:
                ch_title = p[1]
                break
        build_chapter(doc, m, blocks, i, ch_title)
        total += len(blocks)
        print("  第%s章  %-16s %3d 块  ← %s" % (CN_NUM[i], ch_title[:16], len(blocks), fn))

    # 生成目录不需要真实页码，但 Word 里页码在页脚，打开即可见
    doc.save(OUT)
    print("\n已保存:", OUT)
    print("章节数: %d  合计块: %d" % (len(DOCS), total))


if __name__ == "__main__":
    main()
