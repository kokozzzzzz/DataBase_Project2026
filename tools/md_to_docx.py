"""把本仓库 docs/materials 下的 Markdown 转成 docx（标题/列表/表格/代码块）。"""

import argparse
import re
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor


def set_font(run, name="宋体", size=10, bold=False, mono=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    font_name = "Consolas" if mono else name
    run.font.name = font_name
    rpr = run._element.get_or_add_rPr()
    rpr.rFonts.set(qn("w:eastAsia"), name)


def clean(text):
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = text.replace("`", "")
    return text.strip()


def add_table(doc, rows):
    header = [cell.strip() for cell in rows[0].strip("|").split("|")]
    body = [[cell.strip() for cell in row.strip("|").split("|")] for row in rows[2:]]
    table = doc.add_table(rows=1 + len(body), cols=len(header))
    table.style = "Table Grid"
    for index, text in enumerate(header):
        cell = table.cell(0, index)
        cell.text = ""
        run = cell.paragraphs[0].add_run(clean(text))
        set_font(run, size=9, bold=True)
    for r, row in enumerate(body, start=1):
        for c in range(len(header)):
            value = row[c] if c < len(row) else ""
            cell = table.cell(r, c)
            cell.text = ""
            run = cell.paragraphs[0].add_run(clean(value))
            set_font(run, size=9)
    doc.add_paragraph()


def convert(md_path, docx_path, default_font="宋体", base_size=10.5):
    lines = Path(md_path).read_text(encoding="utf-8").splitlines()
    doc = Document()
    buffer = []
    code = False
    code_lines = []

    def flush_paragraph(text_lines):
        for text in text_lines:
            if text.strip():
                run = doc.add_paragraph().add_run(clean(text))
                set_font(run, size=base_size)

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```"):
            if code:
                paragraph = doc.add_paragraph()
                for code_line in code_lines:
                    run = paragraph.add_run(code_line + "\n")
                    set_font(run, size=8.5, mono=True)
                code_lines = []
                code = False
            else:
                flush_paragraph(buffer)
                buffer = []
                code = True
            i += 1
            continue
        if code:
            code_lines.append(line)
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|---"):
            flush_paragraph(buffer)
            buffer = []
            table_rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_rows.append(lines[i])
                i += 1
            add_table(doc, table_rows)
            continue
        if not stripped:
            flush_paragraph(buffer)
            buffer = []
            i += 1
            continue
        image = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$", stripped)
        if image:
            flush_paragraph(buffer)
            buffer = []
            target = (Path(md_path).parent / image.group(2)).resolve()
            if target.is_file():
                from docx.shared import Inches

                doc.add_picture(str(target), width=Inches(6.2))
                caption = doc.add_paragraph()
                run = caption.add_run(image.group(1))
                set_font(run, size=9)
            else:
                run = doc.add_paragraph().add_run(f"【缺图：{image.group(2)}】")
                set_font(run, size=9)
            i += 1
            continue
        if stripped.startswith("# "):
            flush_paragraph(buffer)
            buffer = []
            doc.add_heading(clean(stripped[2:]), level=0)
        elif stripped.startswith("## "):
            flush_paragraph(buffer)
            buffer = []
            doc.add_heading(clean(stripped[3:]), level=1)
        elif stripped.startswith("### "):
            flush_paragraph(buffer)
            buffer = []
            doc.add_heading(clean(stripped[4:]), level=2)
        elif stripped.startswith("#### "):
            flush_paragraph(buffer)
            buffer = []
            doc.add_heading(clean(stripped[5:]), level=3)
        elif stripped.startswith("> "):
            run = doc.add_paragraph().add_run(clean(stripped[2:]))
            set_font(run, size=base_size - 1)
            run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        elif re.match(r"^[-*] ", stripped):
            before = len(buffer)
            flush_paragraph(buffer)
            buffer = []
            paragraph = doc.add_paragraph(style="List Bullet")
            run = paragraph.add_run(clean(stripped[2:]))
            set_font(run, size=base_size)
            _ = before
        elif re.match(r"^\d+\. ", stripped):
            flush_paragraph(buffer)
            buffer = []
            paragraph = doc.add_paragraph(style="List Number")
            run = paragraph.add_run(clean(re.sub(r"^\d+\. ", "", stripped)))
            set_font(run, size=base_size)
        else:
            buffer.append(line)
        i += 1

    flush_paragraph(buffer)
    doc.save(str(docx_path))
    return docx_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    convert(args.source, args.target)
    print("written", args.target)
