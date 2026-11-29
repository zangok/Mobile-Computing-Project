"""Build the report figures and editable Word artifact from committed evidence.

Run with the document workspace's bundled Python (python-docx, ReportLab, pdf2image).
No experiment is rerun. QA PDFs are written under the ignored runs directory.
"""

from pathlib import Path
import json
import re
import statistics

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from reportlab.graphics.shapes import Drawing, String, Line, Circle
from reportlab.graphics import renderPDF
from reportlab.graphics.charts.axes import YValueAxis
from reportlab.lib.colors import HexColor
from pdf2image import convert_from_path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report"
FIG = OUT / "figures"
QA = ROOT / "runs" / "report-qa"
COLORS = ["#64748b", "#21716b", "#8b4d21"]


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def label(d, x, y, text, size=9, anchor="start", bold=False):
    d.add(String(x, y, text, fontName="Helvetica-Bold" if bold else "Helvetica",
                 fontSize=size, textAnchor=anchor, fillColor="#111111"))


def line(d, x1, y1, x2, y2, color="#aab2bc", width=.7, dash=None):
    d.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=width,
               strokeDashArray=dash))


def dot(d, x, y, color, radius=2.7):
    d.add(Circle(x, y, radius, fillColor=color, strokeColor="white", strokeWidth=.4))


def axis(d, x, y, width, height, maximum, step, target=None):
    # ReportLab chart axes establish the numerical scale used by every mark.
    a = YValueAxis()
    a.setPosition(x, y, height)
    a.valueMin, a.valueMax, a.valueStep = 0, maximum, step
    a.labels.fontName, a.labels.fontSize = "Helvetica", 8
    a.labels.dx = -6
    a.strokeColor = HexColor("#616873")
    a.tickLeft = 3
    a.configure([[0, maximum]])
    d.add(a)
    for value in range(step, maximum + 1, step):
        yy = y + height * value / maximum
        line(d, x, yy, x + width, yy, "#e4e7eb", .5)
    line(d, x, y, x + width, y, "#616873")
    if target is not None:
        yy = y + height * target / maximum
        line(d, x, yy, x + width, yy, "#616873", .8, [3, 2])
    return lambda value: y + height * value / maximum


def save_figure(drawing, name):
    pdf = QA / f"{name}.pdf"
    renderPDF.drawToFile(drawing, str(pdf))
    convert_from_path(str(pdf), dpi=216)[0].save(FIG / f"{name}.png")


def figures():
    d = Drawing(480, 220)
    y = axis(d, 48, 35, 410, 155, 70, 10, 1000 / 30)
    label(d, 48, 207, "Final server window time in milliseconds", 11, bold=True)
    label(d, 53, y(1000 / 30) + 5, "30 fps interval", 8)
    summary = read("evidence/formal/timing-summary.json")
    for i, (key, title) in enumerate([("B1", "B1"), ("n-01", "Selected N"), ("a-01", "Selected A")]):
        xx = 117 + i * 135
        reports = [json.loads(p.read_text()) for p in sorted((ROOT / "evidence/formal/timing").glob(f"{key}-*.json"))]
        assert len(reports) == 5
        values = [r["server_window_ms"]["p50"] for r in reports]
        mid = statistics.median(values)
        assert abs(mid - summary["models"][key]["server_window_ms"]["p50"]["median"]) < 1e-8
        for offset, value in zip([-12, -6, 0, 6, 12], values):
            dot(d, xx + offset, y(value), COLORS[i])
        line(d, xx - 25, y(mid), xx + 25, y(mid), COLORS[i], 2)
        label(d, xx, y(max(values)) + 12, f"{mid:.2f} ms", 9, "middle", True)
        label(d, xx, 18, title, 9, "middle")
    save_figure(d, "offline_timing")

    phone = read("evidence/formal/iphone-summary.json")
    d = Drawing(480, 330)
    for col, comparison in enumerate(phone["comparisons"]):
        short = "N" if comparison["candidate"] == "n-01" else "A"
        x = 42 + 244 * col
        for row, metric in enumerate(["delivery", "delay"]):
            y0 = 197 if row == 0 else 41
            maximum, step, target = (100, 25, 97) if row == 0 else (18, 6, .2)
            yy = axis(d, x, y0, 178, 103, maximum, step, target)
            label(d, x, y0 + 119, f"{short} comparison  " + ("Delivery (%)" if row == 0 else "p95 delay (s)"), 10, bold=True)
            left, right = x + 43, x + 136
            for pair in range(1, 6):
                trials = [r for r in comparison["trials"] if r["pair"] == pair]
                b1 = next(r for r in trials if r["mode"] == "b1")["windows"]["60"]
                cand = next(r for r in trials if r["mode"] != "b1")["windows"]["60"]
                def value(t):
                    return t["eligible_delivery_percent"] if metric == "delivery" else (
                        t["preview_delay_ms"]["p95"] / 1000 if t["preview_delay_ms"] else None)
                a, b = value(b1), value(cand)
                offset = (pair - 3) * 2
                if a is not None and b is not None:
                    line(d, left + offset, yy(a), right + offset, yy(b), "#a7adb5", .7)
                if a is not None:
                    dot(d, left + offset, yy(a), COLORS[0], 2.3)
                if b is not None:
                    dot(d, right + offset, yy(b), COLORS[col + 1], 2.3)
            label(d, left, y0 - 15, "B1", 9, "middle")
            label(d, right, y0 - 15, f"Selected {short}", 9, "middle")
            if row == 0:
                label(d, x + 175, yy(97) - 11, "Target 97%", 7.5, "end")
            else:
                label(d, x + 5, yy(.2) + 5, "Target 0.2 s", 7.5)
    label(d, 42, 7, "One N p95 is unavailable because no scored frames were delivered.", 8.5)
    save_figure(d, "mobile_pairs")


def inline(paragraph, text):
    for part in re.split(r"(\[[^\]]+\]\([^)]+\)|\*\*[^*]+\*\*)", text):
        match = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", part)
        if match:
            title, url = match.groups()
            h = OxmlElement("w:hyperlink")
            h.set(qn("r:id"), paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True))
            r = OxmlElement("w:r")
            pr = OxmlElement("w:rPr")
            color = OxmlElement("w:color")
            color.set(qn("w:val"), "205D82")
            pr.append(color)
            r.append(pr)
            t = OxmlElement("w:t")
            t.text = title
            r.append(t)
            h.append(r)
            paragraph._p.append(h)
        elif part.startswith("**"):
            paragraph.add_run(part[2:-2]).bold = True
        else:
            paragraph.add_run(part)


def table(document, rows):
    t = document.add_table(rows=1, cols=len(rows[0]))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    widths = ([1.25, 1.10, 1.1, 1.15, 1.1, 1.15] if len(rows[0]) == 6
              else [1.15, 1.45, 1.35, 1.60, 1.30])
    factor = 6.85 / sum(widths)
    for col, width in zip(t.columns, widths):
        col.width = Inches(width * factor)
    borders = OxmlElement("w:tblBorders")
    for name in ["top", "left", "bottom", "right", "insideH", "insideV"]:
        edge = OxmlElement(f"w:{name}")
        for key, val in {"val": "single", "sz": "5", "color": "D9D9D9"}.items():
            edge.set(qn(f"w:{key}"), val)
        borders.append(edge)
    t._tbl.tblPr.append(borders)
    for index, values in enumerate(rows):
        cells = t.rows[0].cells if index == 0 else t.add_row().cells
        if index == 0:
            header = OxmlElement("w:tblHeader")
            t.rows[0]._tr.get_or_add_trPr().append(header)
        no_split = OxmlElement("w:cantSplit")
        t.rows[index]._tr.get_or_add_trPr().append(no_split)
        for j, (cell, value) in enumerate(zip(cells, values)):
            cell.width = Inches(widths[j] * factor)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            tcpr = cell._tc.get_or_add_tcPr()
            margins = OxmlElement("w:tcMar")
            for side in ["top", "left", "bottom", "right"]:
                side_el = OxmlElement(f"w:{side}")
                side_el.set(qn("w:w"), "85")
                side_el.set(qn("w:type"), "dxa")
                margins.append(side_el)
            tcpr.append(margins)
            shade = OxmlElement("w:shd")
            shade.set(qn("w:fill"), "E7E9EC" if index == 0 else "FFFFFF")
            tcpr.append(shade)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.line_spacing = 1.03
            p.paragraph_format.keep_with_next = index < len(rows) - 1
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(value)
            r.font.size = Pt(9.5)
            r.bold = index == 0
    document.add_paragraph().paragraph_format.space_after = Pt(1)


def build_docx():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    sec.top_margin, sec.bottom_margin = Inches(.75), Inches(.75)
    sec.left_margin, sec.right_margin = Inches(.825), Inches(.825)
    sec.header_distance = sec.footer_distance = Inches(.3)
    for name in ["Normal", "Title", "Subtitle", "Heading 1", "Heading 2", "Caption"]:
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.color.rgb = RGBColor(0, 0, 0)
        rfonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attribute in list(rfonts.attrib):
            if "theme" in attribute.lower():
                del rfonts.attrib[attribute]
        for script in ["ascii", "hAnsi", "cs", "eastAsia"]:
            rfonts.set(qn(f"w:{script}"), "Times New Roman")
        for border in list(style.element.iter(qn("w:pBdr"))):
            border.getparent().remove(border)
    normal = doc.styles["Normal"]
    normal.font.size = Pt(11)
    normal.paragraph_format.line_spacing = 1.08
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.widow_control = True
    for name, size in [("Heading 1", 13), ("Heading 2", 11.5)]:
        st = doc.styles[name]
        st.font.size, st.font.bold = Pt(size), True
        st.paragraph_format.space_before = Pt(10)
        st.paragraph_format.space_after = Pt(4)
        st.paragraph_format.keep_with_next = True
    doc.styles["Title"].font.size = Pt(19)
    doc.styles["Title"].paragraph_format.space_after = Pt(8)
    doc.styles["Caption"].font.size = Pt(9.5)
    doc.styles["Caption"].font.italic = False
    doc.styles["Caption"].font.bold = False
    doc.styles["Caption"].paragraph_format.space_after = Pt(7)
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    doc.core_properties.title = "Profiling Guided Optimization of Mobile Video Denoising on Consumer Hardware"
    doc.core_properties.subject = "Final experimental report"
    doc.core_properties.author = "Mobile Computing course project"
    doc.core_properties.last_modified_by = "Mobile Computing course project"
    doc.core_properties.comments = "Built from REPORT.md and committed experimental evidence."
    lines = (ROOT / "REPORT.md").read_text(encoding="utf-8").splitlines()
    i = 0
    references = False
    while i < len(lines):
        s = lines[i].strip()
        i += 1
        if not s:
            continue
        if s.startswith("# "):
            doc.add_paragraph(s[2:], "Title")
        elif s.startswith("## "):
            references = s == "## References"
            doc.add_paragraph(s[3:], "Heading 1")
        elif s.startswith("### "):
            doc.add_paragraph(s[4:], "Heading 2")
        elif s.startswith("| "):
            rows = [[c.strip() for c in s.strip("|").split("|")]]
            while i < len(lines) and lines[i].strip().startswith("|"):
                row = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in row):
                    rows.append(row)
                i += 1
            table(doc, rows)
        elif s.startswith("!["):
            match = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", s)
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.space_after = Pt(3)
            run = p.add_run()
            pic = run.add_picture(str(ROOT / match[2]), width=Inches(6.85))
            pic._inline.docPr.set("descr", match[1])
        else:
            while i < len(lines) and lines[i].strip():
                s += " " + lines[i].strip()
                i += 1
            caption = s.startswith("Figure ") or (bool(re.match(r"Table \d ", s)) and not s.endswith("."))
            p = doc.add_paragraph(style="Caption" if caption else "Normal")
            if caption and s.startswith("Table "):
                p.paragraph_format.keep_with_next = True
            if references:
                p.paragraph_format.space_after = Pt(6)
                p.paragraph_format.line_spacing = 1.02
            inline(p, s)
            if references:
                for r in p.runs:
                    r.font.size = Pt(10)
    output = OUT / "Profiling_Guided_Optimization_Report.docx"
    doc.save(output)
    print(output.relative_to(ROOT))


if __name__ == "__main__":
    for directory in [OUT, FIG, QA]:
        directory.mkdir(parents=True, exist_ok=True)
    figures()
    build_docx()
