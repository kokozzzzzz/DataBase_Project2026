# -*- coding: utf-8 -*-
"""Word 排版辅助：基于教师模板的封面，提供标题、正文、列表、表格、插图、代码块与目录域的写法。

约定：正文小四（12pt）宋体、1.5 倍行距、首行缩进 2 字符；表格用五号（9pt）；
代码用 Consolas 8pt 单倍行距浅灰底纹；标题使用内置 Heading 样式，便于生成目录域。
"""
from __future__ import annotations

import copy
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

TEMPLATE = (
    Path(__file__).resolve().parents[1]
    / "references/templates/数据库系统课程设计报告模板2026（小组）.docx"
)

BODY_FONT = "宋体"
CODE_FONT = "Consolas"
HEAD_FONT = "宋体"


# --------------------------------------------------------------------------- 基础字体
def set_run_font(run, name=BODY_FONT, size=12, bold=False, color=None, mono=False):
    run.font.name = CODE_FONT if mono else name
    run.font.size = Pt(size)
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), CODE_FONT if mono else name)
    rfonts.set(qn("w:hAnsi"), CODE_FONT if mono else name)
    if color:
        run.font.color.rgb = RGBColor(*color)


def _fmt(paragraph, *, size=12, line=1.5, first_indent=None, before=0, after=0, align=None):
    pf = paragraph.paragraph_format
    pf.line_spacing = line
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    if first_indent is not None:
        pf.first_line_indent = Pt(first_indent)
    if align is not None:
        paragraph.alignment = align


def shade(paragraph_or_cell, fill="F2F2F2"):
    element = paragraph_or_cell._p if hasattr(paragraph_or_cell, "_p") else paragraph_or_cell._tc
    pr = element.get_or_add_pPr() if hasattr(element, "get_or_add_pPr") else element.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


# --------------------------------------------------------------------------- 文档骨架
def open_template():
    doc = Document(str(TEMPLATE))
    body = doc.element.body
    children = list(body.iterchildren())
    # 封面：段落(校徽/插图) + 3 列封面表 + 2 个空段落（其中含分页符）
    kinds = [child.tag.split("}")[1] for child in children[:4]]
    if kinds != ["p", "tbl", "p", "p"]:
        raise AssertionError(f"模板结构与预期不一致：{kinds}")
    for child in children[4:]:
        if child.tag.split("}")[1] != "sectPr":
            body.remove(child)
    _fill_cover(doc)
    _configure_styles(doc)
    return doc


def _fill_cover(doc):
    replacements = {
        "小组名称：": "小组名称：第9小组",
        "小组成员：张三（组长）、李四": "小组成员：李雪宁（组长）、徐伊子、赵雨薇、王紫馨",
        "撰写时间：****年****月***日": "撰写时间：2026年12月20日",
        "文档版本：V1.0": "文档版本：V1.0",
    }
    seen = set()
    table = doc.tables[0]
    for row in table.rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                if paragraph._p in seen:
                    continue
                seen.add(paragraph._p)
                for run in paragraph.runs:
                    text = run.text
                    for old, new in replacements.items():
                        if old in text:
                            text = text.replace(old, new)
                    if text != run.text:
                        run.text = text
    # 封面副标题写在紧跟封面表的第一个空段落
    subtitle = doc.paragraphs[1]
    subtitle.text = ""
    run = subtitle.add_run("——新能源汽车充电桩运营服务平台的设计与实现（小组报告）")
    set_run_font(run, size=16, bold=True)
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _fmt(subtitle, size=16, line=1.5, before=6, after=6, align=WD_ALIGN_PARAGRAPH.CENTER)


def _configure_styles(doc):
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.size = Pt(12)
    normal.font.name = BODY_FONT
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    specs = {"Heading 1": (16, 18, 6), "Heading 2": (14, 12, 4), "Heading 3": (12, 8, 3)}
    for name, (size, before, after) in specs.items():
        style = styles[name]
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.font.name = HEAD_FONT
        rpr = style.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.insert(0, rfonts)
        rfonts.set(qn("w:eastAsia"), HEAD_FONT)
        rfonts.set(qn("w:ascii"), HEAD_FONT)
        rfonts.set(qn("w:hAnsi"), HEAD_FONT)
        pf = style.paragraph_format
        pf.space_before = Pt(before)
        pf.space_after = Pt(after)
        pf.line_spacing = 1.5
        pf.keep_with_next = True
        pf.page_break_before = name == "Heading 1"


# --------------------------------------------------------------------------- 段落元素
def h1(doc, text):
    para = doc.add_paragraph(text, style="Heading 1")
    return para


def h2(doc, text):
    return doc.add_paragraph(text, style="Heading 2")


def h3(doc, text):
    return doc.add_paragraph(text, style="Heading 3")


def p(doc, text, *, size=12, bold=False, align=None, indent=True, before=0, after=0, color=None):
    paragraph = doc.add_paragraph()
    run = paragraph.add_run(text)
    set_run_font(run, size=size, bold=bold, color=color)
    _fmt(paragraph, size=size, line=1.5, first_indent=24 if indent else None, before=before, after=after, align=align)
    return paragraph


def items(doc, lines, *, prefix="（{n}）", size=12, start=1):
    """编号条目：悬挂缩进，便于逐条列举（模板要求“分条清晰列举”）。"""
    for offset, line in enumerate(lines):
        paragraph = doc.add_paragraph()
        run = paragraph.add_run(prefix.format(n=start + offset) + line)
        set_run_font(run, size=size)
        pf = paragraph.paragraph_format
        pf.line_spacing = 1.5
        pf.left_indent = Pt(24)
        pf.first_line_indent = Pt(-24)
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)


def caption(doc, text, *, before=6, after=2):
    paragraph = doc.add_paragraph()
    run = paragraph.add_run(text)
    set_run_font(run, size=10.5, bold=True)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _fmt(paragraph, size=10.5, line=1.25, before=before, after=after, align=WD_ALIGN_PARAGRAPH.CENTER)
    paragraph.paragraph_format.keep_with_next = True
    return paragraph


def figure(doc, path, cap, *, width_cm=15.0):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _fmt(paragraph, size=12, line=1.0, before=6, after=2, align=WD_ALIGN_PARAGRAPH.CENTER)
    paragraph.add_run().add_picture(str(path), width=Cm(width_cm))
    paragraph.paragraph_format.keep_with_next = True
    caption(doc, cap, before=0, after=6)


def table(doc, headers, rows, *, header_fill="DCE6F1", size=9, header_size=9):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = True
    for index, text in enumerate(headers):
        cell = tbl.cell(0, index)
        cell.text = ""
        run = cell.paragraphs[0].add_run(str(text))
        set_run_font(run, size=header_size, bold=True)
        _fmt(cell.paragraphs[0], size=header_size, line=1.15, before=1, after=1)
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        shade(cell, header_fill)
    tr_pr = tbl.rows[0]._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    tr_pr.append(repeat)
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row):
            cell = tbl.cell(r, c)
            cell.text = ""
            text = "" if value is None else str(value)
            lines = text.split("\n")
            paragraph = cell.paragraphs[0]
            for li, line in enumerate(lines):
                if li:
                    paragraph = cell.add_paragraph()
                run = paragraph.add_run(line)
                set_run_font(run, size=size)
                _fmt(paragraph, size=size, line=1.1, before=0.5, after=0.5)
    doc.add_paragraph()
    return tbl


def code(doc, text, *, size=8, mono=True):
    lines = text.rstrip("\n").split("\n")
    for line in lines:
        paragraph = doc.add_paragraph()
        run = paragraph.add_run(line if line else " ")
        set_run_font(run, size=size, mono=mono)
        pf = paragraph.paragraph_format
        pf.line_spacing = 1.0
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.left_indent = Pt(6)
        shade(paragraph, "F5F5F5")
    doc.add_paragraph()


def page_break(doc):
    doc.add_page_break()


def toc_field(doc, levels="1-3"):
    paragraph = doc.add_paragraph()
    run = paragraph.add_run()
    fld = OxmlElement("w:fldChar")
    fld.set(qn("w:fldCharType"), "begin")
    fld.set(qn("w:dirty"), "true")
    run._r.append(fld)
    instr_run = paragraph.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f' TOC \\o "{levels}" \\h \\z \\u '
    instr_run._r.append(instr)
    sep_run = paragraph.add_run()
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    sep_run._r.append(sep)
    placeholder = paragraph.add_run("（目录需在 Word 中更新域后显示：按 Ctrl+A 后按 F9，或右键→更新域）")
    set_run_font(placeholder, size=10.5, color=(0x80, 0x80, 0x80))
    end_run = paragraph.add_run()
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    end_run._r.append(end)
    return paragraph


def landscape(doc):
    section = doc.add_section(WD_SECTION.NEW_PAGE)
    width, height = section.page_width, section.page_height
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = height, width
    return section


def portrait(doc):
    section = doc.add_section(WD_SECTION.NEW_PAGE)
    width, height = section.page_width, section.page_height
    section.orientation = WD_ORIENT.PORTRAIT
    if width > height:
        section.page_width, section.page_height = height, width
    return section


def add_footer_page_number(doc):
    """在默认页脚追加以“第 X 页 共 Y 页”形式（模板页脚已有页码域则跳过）。"""
    for section in doc.sections:
        footer = section.footer
        xml = footer._element.xml
        if "PAGE" in xml:
            continue
        paragraph = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for text in ("第 ",):
            run = paragraph.add_run(text)
            set_run_font(run, size=9)
        _append_field(paragraph, "PAGE")
        run = paragraph.add_run(" 页")
        set_run_font(run, size=9)


def _append_field(paragraph, instr):
    run = paragraph.add_run()
    fld = OxmlElement("w:fldChar")
    fld.set(qn("w:fldCharType"), "begin")
    run._r.append(fld)
    run2 = paragraph.add_run()
    text = OxmlElement("w:instrText")
    text.set(qn("xml:space"), "preserve")
    text.text = f" {instr} "
    run2._r.append(text)
    run3 = paragraph.add_run()
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run3._r.append(end)


def clone_paragraph_style(src, dst):
    dst._p.insert(0, copy.deepcopy(src._p.pPr)) if src._p.pPr is not None else None
