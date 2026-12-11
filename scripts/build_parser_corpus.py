"""
scripts/build_parser_corpus.py
Builds the labelled parser corpus in tests/fixtures/parser_corpus/: synthetic resumes in the
layouts that break naive PDF and DOCX extraction, plus truth.json with the expected results.

The files are synthetic (one invented candidate, Priya Sharma). They measure layout handling,
not accuracy on real resumes. Re-run this script only to change the corpus; the generated files
are committed so tests do not depend on fonts installed on the test machine.

    python scripts/build_parser_corpus.py
"""

import io
import json
import os
import sys

from docx import Document
from docx.oxml import parse_xml
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tests", "fixtures", "parser_corpus")
W, H = A4

FONT, BOLD = "Helvetica", "Helvetica-Bold"
if os.path.exists("C:/Windows/Fonts/arial.ttf"):
    pdfmetrics.registerFont(TTFont("ArialU", "C:/Windows/Fonts/arial.ttf"))
    pdfmetrics.registerFont(TTFont("ArialUB", "C:/Windows/Fonts/arialbd.ttf"))
    FONT, BOLD = "ArialU", "ArialUB"

NAME, TITLE = "Priya Sharma", "Senior Data Analyst"
EMAIL, PHONE = "priya.sharma@example.com", "+91 98765 43210"
SKILLS = ["Python", "SQL", "Power BI", "Docker", "Kubernetes", "Tableau"]
EDUCATION = ["MBA, Business Analytics", "IIM Bangalore, 2021", "B.Tech, Computer Science", "VIT Vellore, 2017"]
SUMMARY = ["Data analyst with six years of experience building reporting pipelines",
           "and forecasting models for retail and fintech clients."]
JOBS = [
    ("Senior Data Analyst, Flipkart", "Jan 2021 - Present", [
        "Built a demand forecasting model that cut stockouts by 18%.",
        "Automated weekly reporting in Power BI, saving 12 hours per week.",
        "Led a team of four analysts across two product lines."]),
    ("Data Analyst, Infosys", "Jul 2017 - Dec 2020", [
        "Designed SQL data marts for a banking client with 40 million rows.",
        "Migrated ETL jobs to Docker containers on Kubernetes."]),
]

SIDEBAR = [("h", "CONTACT"), ("t", EMAIL), ("t", PHONE), ("t", "Bengaluru, India"), ("h", "SKILLS")] + \
          [("t", s) for s in SKILLS] + [("h", "EDUCATION")] + [("t", e) for e in EDUCATION]
MAIN = [("name", NAME), ("t", TITLE), ("h", "SUMMARY")] + [("t", s) for s in SUMMARY] + [("h", "EXPERIENCE")]
for role, dates, bullets in JOBS:
    MAIN.append(("b", f"{role}  {dates}"))
    MAIN.extend(("t", b) for b in bullets)

SIZES = {"name": 18, "h": 11, "b": 10}
STEPS = {"name": 0, "h": 22, "b": 16}


def _font(kind):
    return (BOLD if kind in ("name", "h", "b") else FONT), SIZES.get(kind, 9.5)


def _words(items):
    return [w for _, t in items for w in t.split()]


def _base_truth(**extra):
    truth = {"name": NAME, "email": EMAIL, "phone": PHONE, "skills": SKILLS,
             "sections": ["summary", "experience", "skills", "education"],
             "words": _words(MAIN + SIDEBAR), "column_groups": None, "ocr": False, "no_text": False}
    truth.update(extra)
    return truth


# ---------- PDF cases ----------

def pdf_single_column_right_dates(path):
    """Single column, dates right-aligned on the role line (must not be mistaken for a column)."""
    c = canvas.Canvas(path, pagesize=A4)
    y = H - 60
    for kind, text in MAIN:
        font, size = _font(kind)
        y -= STEPS.get(kind, 13)
        c.setFont(font, size)
        if kind == "b":
            role, dates = text.split("  ")
            c.drawString(50, y, role)
            c.drawRightString(W - 50, y, dates)
        else:
            c.drawString(50, y, text)
    for kind, text in SIDEBAR:
        font, size = _font(kind)
        y -= STEPS.get(kind, 13)
        c.setFont(font, size)
        c.drawString(50, y, text)
    c.save()
    return _base_truth()


def pdf_two_column_sidebar_left(path):
    """Narrow sidebar on the left, written first in the file; name at the top of the main column."""
    c = canvas.Canvas(path, pagesize=A4)
    y = H - 60
    for kind, text in SIDEBAR:
        font, size = _font(kind)
        y -= STEPS.get(kind, 13)
        c.setFont(font, size)
        c.drawString(40, y, text)
    y = H - 60
    for kind, text in MAIN:
        font, size = _font(kind)
        y -= STEPS.get(kind, 13)
        c.setFont(font, size)
        c.drawString(220, y, text)
    c.save()
    return _base_truth(column_groups=[_words(SIDEBAR), _words(MAIN)])


def pdf_two_column_header_band(path):
    """Full-width header (name and contact across the page), then main column left, sidebar right."""
    c = canvas.Canvas(path, pagesize=A4)
    c.setFont(BOLD, 20)
    c.drawCentredString(W / 2, H - 60, NAME)
    c.setFont(FONT, 9.5)
    c.drawCentredString(W / 2, H - 80, f"{TITLE} | {EMAIL} | {PHONE} | Bengaluru, India")
    y = H - 110
    for kind, text in MAIN[2:]:
        font, size = _font(kind)
        y -= STEPS.get(kind, 13)
        c.setFont(font, size)
        c.drawString(40, y, text)
    y = H - 110
    for kind, text in SIDEBAR[4:]:
        font, size = _font(kind)
        y -= STEPS.get(kind, 13)
        c.setFont(font, size)
        c.drawString(400, y, text)
    c.save()
    return _base_truth(words=_words(MAIN[2:] + SIDEBAR[4:]) + NAME.split(),
                       column_groups=[_words(MAIN[2:]), _words(SIDEBAR[4:])])


def pdf_space_width_gaps(path):
    """Every word placed separately, gap of one space width, no space glyphs (LaTeX-style)."""
    c = canvas.Canvas(path, pagesize=A4)
    y = H - 60
    for kind, text in MAIN + SIDEBAR:
        font, size = _font(kind)
        y -= STEPS.get(kind, 13)
        x = 50
        for word in text.split():
            c.setFont(font, size)
            c.drawString(x, y, word)
            x += pdfmetrics.stringWidth(word + " ", font, size)
    c.save()
    return _base_truth()


def pdf_tight_gaps(path):
    """Words placed with a gap of 0.13 em and no space glyphs (tight exporters)."""
    c = canvas.Canvas(path, pagesize=A4)
    y = H - 60
    for kind, text in MAIN + SIDEBAR:
        font, size = _font(kind)
        y -= STEPS.get(kind, 13)
        x = 50
        for word in text.split():
            c.setFont(font, size)
            c.drawString(x, y, word)
            x += pdfmetrics.stringWidth(word, font, size) + 1.2
    c.save()
    return _base_truth()


def pdf_letter_spaced_headings(path):
    """Section headings drawn with wide character spacing (design templates)."""
    c = canvas.Canvas(path, pagesize=A4)
    y = H - 60
    for kind, text in MAIN + SIDEBAR:
        font, size = _font(kind)
        y -= STEPS.get(kind, 13)
        t = c.beginText(50, y)
        t.setFont(font, size)
        t.setCharSpace(4 if kind == "h" else 0)
        t.textOut(text)
        c.drawText(t)
    c.save()
    return _base_truth()


def pdf_glyphs(path):
    """Icon bullets, ligatures, curly quotes, a soft hyphen, a word split across lines."""
    lines = [
        NAME, EMAIL, "EXPERIENCE",
        "\u2022 Certi\ufb01ed Scrum Master; led e\ufb03cient \u201cdata-\ufb01rst\u201d reviews",
        "\u25aa Built work\ufb02ows for \ufb01nance teams",
        "\u2022 Improved forecasting accu-",
        "racy by 12% through feature engineering",
        "\u2013 Managed stake\u00adholder reporting",
        "SKILLS",
        "Python \u00b7 SQL \u00b7 Power BI \u00b7 Tableau",
    ]
    c = canvas.Canvas(path, pagesize=A4)
    y = H - 60
    for line in lines:
        c.setFont(FONT, 10)
        y -= 16
        c.drawString(50, y, line)
    c.save()
    return {"name": NAME, "email": EMAIL, "phone": None, "skills": ["Python", "SQL", "Power BI", "Tableau"],
            "sections": ["experience", "skills"], "column_groups": None, "ocr": False, "no_text": False,
            "words": ["Certified", "efficient", "workflows", "finance", "accuracy", "stakeholder", "data-first",
                      "Managed", "reporting"]}


def pdf_table_header_footer(path):
    """Skills in a ruled table; a running header and page numbers on both pages."""
    c = canvas.Canvas(path, pagesize=A4)
    for page in (1, 2):
        c.setFont(FONT, 8)
        c.drawString(50, H - 30, f"{NAME} | {EMAIL} | {PHONE}")
        c.drawString(W - 120, 30, f"Page {page} of 2")
        y = H - 70
        if page == 1:
            c.setFont(BOLD, 11)
            c.drawString(50, y, "SKILLS")
            y -= 20
            for row in (SKILLS[:3], SKILLS[3:]):
                for i, cell in enumerate(row):
                    x = 50 + i * 150
                    c.rect(x, y - 4, 150, 16)
                    c.setFont(FONT, 9)
                    c.drawString(x + 5, y, cell)
                y -= 16
            y -= 20
            c.setFont(BOLD, 11)
            c.drawString(50, y, "EXPERIENCE")
            for role, dates, bullets in JOBS:
                y -= 16
                c.setFont(BOLD, 10)
                c.drawString(50, y, f"{role}  {dates}")
                for b in bullets:
                    y -= 13
                    c.setFont(FONT, 9.5)
                    c.drawString(50, y, b)
        else:
            c.setFont(BOLD, 11)
            c.drawString(50, y, "EDUCATION")
            for e in EDUCATION:
                y -= 14
                c.setFont(FONT, 9.5)
                c.drawString(50, y, e)
        c.showPage()
    c.save()
    words = [w for role, d, bs in JOBS for t in [role] + bs for w in t.split()] + _words([("t", e) for e in EDUCATION])
    return {"name": NAME, "email": EMAIL, "phone": PHONE, "skills": SKILLS,
            "sections": ["experience", "skills", "education"], "column_groups": None, "ocr": False,
            "no_text": False, "words": [w for s in SKILLS for w in s.split()] + words,
            "max_header_repeats": 1, "no_page_numbers": True}


def pdf_scanned(path):
    """Image-only page: no text layer at all."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("L", (1240, 1754), 255)
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30)
    except OSError:
        f = ImageFont.load_default()
    lines = [NAME, TITLE, "EXPERIENCE", "Senior Data Analyst, Flipkart Jan 2021 - Present",
             "Built a demand forecasting model that cut stockouts by 18%.", "SKILLS", "Python, SQL, Power BI"]
    y = 90
    for text in lines:
        d.text((100, y), text, fill=0, font=f)
        y += 52
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    from reportlab.lib.utils import ImageReader
    c = canvas.Canvas(path, pagesize=A4)
    c.drawImage(ImageReader(io.BytesIO(buf.getvalue())), 0, 0, W, H)
    c.save()
    return {"name": NAME, "email": None, "phone": None, "skills": ["Python", "SQL", "Power BI"],
            "sections": ["experience", "skills"], "column_groups": None, "ocr": True, "no_text": False,
            "words": ["Priya", "Sharma", "EXPERIENCE", "Flipkart", "forecasting", "stockouts", "Python"]}


def pdf_blank(path):
    c = canvas.Canvas(path, pagesize=A4)
    c.showPage()
    c.save()
    return {"name": None, "email": None, "phone": None, "skills": [], "sections": [], "column_groups": None,
            "ocr": False, "no_text": True, "words": []}


# ---------- DOCX cases ----------

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
MC_NS = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
WPS_NS = 'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"'
V_NS = 'xmlns:v="urn:schemas-microsoft-com:vml"'
A_NS = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
WP_NS = 'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"'


def _textbox_run(lines):
    paras = "".join(f"<w:p><w:r><w:t xml:space=\"preserve\">{t}</w:t></w:r></w:p>" for t in lines)
    return parse_xml(
        f'<w:r {W_NS} {MC_NS} {WPS_NS} {V_NS} {A_NS} {WP_NS}>'
        '<mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wp:anchor><a:graphic>'
        '<a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        f'<wps:wsp><wps:txbx><w:txbxContent>{paras}</w:txbxContent></wps:txbx></wps:wsp>'
        '</a:graphicData></a:graphic></wp:anchor></w:drawing></mc:Choice>'
        f'<mc:Fallback><w:pict><v:shape><v:textbox><w:txbxContent>{paras}</w:txbxContent>'
        '</v:textbox></v:shape></w:pict></mc:Fallback></mc:AlternateContent></w:r>')


def docx_textboxes(path):
    """Sidebar (contact and skills) inside a text box, with Word's duplicate VML fallback copy."""
    doc = Document()
    anchor = doc.add_paragraph(NAME)
    anchor._p.append(_textbox_run(["CONTACT", EMAIL, PHONE, "Bengaluru, India", "SKILLS"] + SKILLS))
    doc.add_paragraph(TITLE)
    doc.add_paragraph("SUMMARY")
    for s in SUMMARY:
        doc.add_paragraph(s)
    doc.add_paragraph("EXPERIENCE")
    for role, dates, bullets in JOBS:
        doc.add_paragraph(f"{role}  {dates}")
        for b in bullets:
            doc.add_paragraph(b, style="List Bullet")
    doc.add_paragraph("EDUCATION")
    for e in EDUCATION:
        doc.add_paragraph(e)
    doc.save(path)
    return _base_truth(max_line_repeats={EMAIL: 1, "Kubernetes": 1})


def docx_header_contact_table(path):
    """Contact line in the page header, skills in a table, list-bullet experience."""
    doc = Document()
    doc.sections[0].header.paragraphs[0].text = f"{EMAIL} | {PHONE} | Bengaluru, India"
    doc.add_paragraph(NAME)
    doc.add_paragraph(TITLE)
    doc.add_paragraph("SUMMARY")
    for s in SUMMARY:
        doc.add_paragraph(s)
    doc.add_paragraph("SKILLS")
    table = doc.add_table(rows=2, cols=3)
    for r, row in enumerate((SKILLS[:3], SKILLS[3:])):
        for i, cell in enumerate(row):
            table.cell(r, i).text = cell
    doc.add_paragraph("EXPERIENCE")
    for role, dates, bullets in JOBS:
        doc.add_paragraph(f"{role}  {dates}")
        for b in bullets:
            doc.add_paragraph(b, style="List Bullet")
    doc.add_paragraph("EDUCATION")
    for e in EDUCATION:
        doc.add_paragraph(e)
    doc.save(path)
    return _base_truth(words=[w for w in _words(MAIN + SIDEBAR) if w != "CONTACT"], bullet_lines=5)


CASES = [
    ("single_column_right_dates.pdf", pdf_single_column_right_dates),
    ("two_column_sidebar_left.pdf", pdf_two_column_sidebar_left),
    ("two_column_header_band.pdf", pdf_two_column_header_band),
    ("space_width_gaps.pdf", pdf_space_width_gaps),
    ("tight_gaps.pdf", pdf_tight_gaps),
    ("letter_spaced_headings.pdf", pdf_letter_spaced_headings),
    ("glyphs_ligatures.pdf", pdf_glyphs),
    ("table_header_footer.pdf", pdf_table_header_footer),
    ("scanned_image.pdf", pdf_scanned),
    ("blank_page.pdf", pdf_blank),
    ("textboxes.docx", docx_textboxes),
    ("header_contact_table.docx", docx_header_contact_table),
]


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    truth = {}
    for filename, builder in CASES:
        truth[filename] = builder(os.path.join(OUT, filename))
        truth[filename]["description"] = (builder.__doc__ or "").strip()
    with open(os.path.join(OUT, "truth.json"), "w", encoding="utf-8") as fh:
        json.dump(truth, fh, indent=2, ensure_ascii=False)
    print(f"Wrote {len(CASES)} cases to {OUT} (font: {FONT})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
