"""Build a 2-column IEEE-style demonstration paper from the Markdown source."""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "demo-paper.md"
DOCX_OUT = ROOT / "docs" / "PROSPECT-System-Demonstration-Paper.docx"


def set_two_columns(section) -> None:
    sect_pr = section._sectPr
    cols = sect_pr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}cols")
    if cols is None:
        cols = OxmlElement("w:cols")
        sect_pr.append(cols)
    cols.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}num", "2")
    cols.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}space", "360")


def set_cell_margins(cell, top=60, start=60, bottom=60, end=60) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(f"{{http://schemas.openxmlformats.org/wordprocessingml/2006/main}}{margin}")
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}w", str(value))


def add_page_number(section) -> None:
    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fldCharType", "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.text = "PAGE"
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fldCharType", "end")
    run._r.append(fld_char1)
    run._r.append(instr_text)
    run._r.append(fld_char2)


def inline_format(paragraph, text: str) -> None:
    for chunk in re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))", text):
        if not chunk:
            continue
        run = paragraph.add_run()
        if chunk.startswith("**") and chunk.endswith("**"):
            run.bold = True
            run.text = chunk[2:-2]
        elif chunk.startswith("`") and chunk.endswith("`"):
            run.font.name = "Courier New"
            run.text = chunk[1:-1]
        else:
            run.text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", chunk)


def build() -> None:
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    document = Document()
    section = document.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.65)
    section.right_margin = Inches(0.65)
    set_two_columns(section)
    add_page_number(section)

    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(9.5)
    normal.font.color.rgb = RGBColor(0, 0, 0)
    normal.paragraph_format.space_after = Pt(3)
    normal.paragraph_format.line_spacing = 1.0

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(5)
    run = title.add_run("PROSPECT: Evidence-Grounded Supervisor Discovery and Outreach")
    run.font.name = "Times New Roman"
    run.font.size = Pt(22)
    run.bold = True

    authors = document.add_paragraph()
    authors.alignment = WD_ALIGN_PARAGRAPH.CENTER
    authors.paragraph_format.space_after = Pt(2)
    run = authors.add_run("Mishal Fatima and Abdullah Amin")
    run.font.name = "Times New Roman"
    run.font.size = Pt(10)
    run.bold = True

    affiliation = document.add_paragraph()
    affiliation.alignment = WD_ALIGN_PARAGRAPH.CENTER
    affiliation.paragraph_format.space_after = Pt(8)
    run = affiliation.add_run("FAST-NUCES, Department of Computer Science | AI-4009 Generative AI")
    run.font.name = "Times New Roman"
    run.font.size = Pt(9)

    i = 0
    while i < len(lines):
        raw = lines[i].strip()
        if not raw:
            i += 1
            continue
        if raw.startswith("# "):
            i += 1
            continue
        if raw.startswith("## "):
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_before = Pt(5)
            paragraph.paragraph_format.space_after = Pt(3)
            paragraph.paragraph_format.keep_with_next = True
            run = paragraph.add_run(raw[3:].upper())
            run.font.name = "Times New Roman"
            run.font.size = Pt(11)
            run.bold = True
            i += 1
            continue
        if raw.startswith("### "):
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_before = Pt(3)
            paragraph.paragraph_format.space_after = Pt(2)
            paragraph.paragraph_format.keep_with_next = True
            run = paragraph.add_run(raw[4:])
            run.font.name = "Times New Roman"
            run.font.size = Pt(10)
            run.bold = True
            run.italic = True
            i += 1
            continue
        if raw.startswith("| ") and i + 1 < len(lines) and re.match(r"^\|\s*-+", lines[i + 1]):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            cells = [[c.strip() for c in line.strip("|").split("|")] for line in table_lines
                     if not re.match(r"^\|\s*:?-+", line)]
            if cells:
                table = document.add_table(rows=len(cells), cols=len(cells[0]))
                table.alignment = WD_TABLE_ALIGNMENT.CENTER
                table.style = "Table Grid"
                for r, row in enumerate(cells):
                    for c, value in enumerate(row):
                        cell = table.cell(r, c)
                        set_cell_margins(cell)
                        cell.text = ""
                        p = cell.paragraphs[0]
                        p.paragraph_format.space_after = Pt(0)
                        run = p.add_run(re.sub(r"\*\*([^*]+)\*\*", r"\1", value))
                        run.font.name = "Times New Roman"
                        run.font.size = Pt(7.5)
                        if r == 0:
                            run.bold = True
            continue
        if raw.startswith("- "):
            paragraph = document.add_paragraph(style="List Bullet")
            paragraph.paragraph_format.left_indent = Inches(0.18)
            paragraph.paragraph_format.first_line_indent = Inches(-0.12)
            inline_format(paragraph, raw[2:])
            i += 1
            continue
        if re.match(r"^\d+\.\s+", raw):
            text = re.sub(r"^\d+\.\s+", "", raw)
            paragraph = document.add_paragraph(style="List Number")
            paragraph.paragraph_format.left_indent = Inches(0.18)
            paragraph.paragraph_format.first_line_indent = Inches(-0.12)
            inline_format(paragraph, text)
            i += 1
            continue
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.first_line_indent = Inches(0.15)
        paragraph.paragraph_format.keep_together = False
        inline_format(paragraph, raw)
        i += 1

    document.save(DOCX_OUT)


if __name__ == "__main__":
    build()
