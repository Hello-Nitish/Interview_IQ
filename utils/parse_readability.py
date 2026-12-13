"""
utils/parse_readability.py
Deterministic "can the software read this file?" check for resumes.

No LLM is used. The same file always produces the same score. The design follows the
publicly documented rubric of ATS Verification (see the methodology in the research note
docs/ATS_RESEARCH_AND_NEXT_PHASE.md):

    score = max(0, 100 - 15 * critical - 5 * warning - 1 * info)

Checks answer one question: does the text a parser extracts match what a person sees?
Recruiter-style quality checks (wording, impact, length) belong to the content score
(utils/content_score.py), not here. Personal-detail flags (utils/recruiter_checks.py) are returned
alongside and never change this score.

Known limits (stated, not hidden):
- No OCR. A scanned PDF is reported as "no text layer", not read.
- Column detection is heuristic (word-gap clustering on PDF pages). It can miss a layout
  that uses no visible gap, and it can flag a table as columns.
- DOCX headers, footers and text boxes are inspected for contact details and presence,
  but their text is not part of the extracted text (matching utils/document_parser.py).
"""

import io
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from utils.document_parser import DocumentParser
from utils.heuristic_extractors import EMAIL_PATTERN, PHONE_PATTERN, SECTION_HEADINGS
from utils.keyword_coverage import _terms_in_requirement, _vocabulary, load_synonym_map
from utils.recruiter_checks import recruiter_flags

SEVERITY_PENALTY = {"critical": 15, "warning": 5, "info": 1}
BAND_CLEAN = 90
BAND_MINOR = 75

MONTHS = (
    "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
    "january", "february", "march", "april", "june", "july", "august", "september",
    "october", "november", "december",
)
MONTH_YEAR = re.compile(
    r"(\b\d{1,2}/\d{4}\b)|(\b(?:" + "|".join(MONTHS) + r")\.?,?\s+\d{4}\b)", re.IGNORECASE
)
YEAR_RANGE = re.compile(r"\b((?:19|20)\d{2})\s*[-–—]\s*((?:19|20)\d{2}|present|current)\b", re.IGNORECASE)
# One word of a name, in any alphabet. An initial ('R') is a word too.
NAME_WORD = re.compile(r"[^\W\d_](?:[^\W\d_]|[.'\-])*")
NAME_STOP = {
    "resume", "curriculum", "vitae", "cv", "profile", "contact", "summary", "objective",
    "email", "phone", "linkedin", "github", "portfolio", "address", "experience", "education",
    "skills", "projects", "work", "history", "professional", "technical", "languages",
}
PUA_OR_REPLACEMENT = re.compile(r"[-�]")
SMART_QUOTES = re.compile(r"[“”‘’]")
GLUED_DASH = re.compile(r"\w[—–]\w")

# Heading lookup: lowercase alias -> section key (from the shared heuristic module).
HEADING_LOOKUP: Dict[str, str] = {}
for _key, _aliases in SECTION_HEADINGS.items():
    for _alias in _aliases:
        HEADING_LOOKUP[_alias] = _key
REQUIRED_SECTIONS = ("experience", "education", "skills")


def _finding(fid: str, severity: str, label: str, detail: str, fix: str, evidence: str = "") -> Dict[str, Any]:
    return {
        "id": fid,
        "severity": severity,
        "label": label,
        "detail": detail,
        "fix": fix,
        "evidence": evidence,
    }


def _heading_key(line: str) -> Optional[str]:
    cleaned = re.sub(r"^[#\s]+", "", line).strip().rstrip(":").strip().lower()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return HEADING_LOOKUP.get(cleaned) or next(
        (key for alias, key in HEADING_LOOKUP.items() if alias.replace(" ", "") == cleaned.replace(" ", "")), None)


def _real_phones(text: str) -> List[str]:
    """Phone matches with at least 10 digits, so date ranges like '2014 - 2018' are ignored."""
    return [p for p in PHONE_PATTERN.findall(text) if len(re.sub(r"\D", "", p)) >= 10]


def _detect_sections(lines: List[str]) -> Dict[str, List[str]]:
    sections: Dict[str, List[str]] = {}
    current: Optional[str] = None
    for line in lines:
        key = _heading_key(line)
        if key is not None:
            current = key
            sections.setdefault(key, [])
            continue
        if current is not None and line.strip():
            sections[current].append(line)
    return sections


def _looks_like_name(line: str) -> bool:
    """Two to four capitalised words, at least one longer than an initial."""
    words = line.split()
    return (2 <= len(words) <= 4 and any(len(w.strip(".")) > 1 for w in words)
            and all(w[0].isupper() and NAME_WORD.fullmatch(w) for w in words))


def _find_name(lines: List[str]) -> Tuple[Optional[str], Optional[str]]:
    """Returns (name, problem) where problem is 'merged', 'not_found' or None."""
    # 'PriyaSharma' on the first line: the space between first and last name was lost.
    first = lines[0].strip() if lines else ""
    if len(first) >= 9 and re.fullmatch(r"(?:[A-Z][a-z]+){2,}", first):
        return None, "merged"
    for line in lines[:6]:
        stripped = line.split("|", 1)[0].strip()  # 'Name | email | phone' headers
        if not stripped:
            continue
        words = {w.lower() for w in re.split(r"\s+", stripped)}
        if words & NAME_STOP or _heading_key(stripped):
            continue  # a heading such as EXPERIENCE is not a merged name
        if re.fullmatch(r"[A-Za-z]{9,}", stripped) and stripped.isupper():
            return None, "merged"
        if _looks_like_name(stripped):
            return stripped, None
    return None, "not_found"


def _has_year_only_range(lines: List[str]) -> bool:
    for line in lines:
        for m in YEAR_RANGE.finditer(line):
            span_text = line[max(0, m.start() - 12): m.end() + 2]
            if not MONTH_YEAR.search(span_text):
                return True
    return False


# ---------- PDF layout (pdfplumber) ----------

def _pdf_layout(file_bytes: bytes) -> Optional[Dict[str, Any]]:
    """
    Detects side-by-side columns and the order they are read in the file's content stream.
    Returns None when pdfplumber is unavailable or fails.
    """
    try:
        import pdfplumber
    except Exception:
        return None

    two_col_pages = 0
    stream_sides: List[str] = []
    main_is_left_votes = 0
    main_is_right_votes = 0
    page_count = 0
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            page_count = len(pdf.pages)
            for page in pdf.pages:
                width = float(page.width or 0)
                words = page.extract_words(use_text_flow=True, keep_blank_chars=False) or []
                if not words or width <= 0:
                    continue
                gutter = _page_gutter(words, width)
                if gutter is None:
                    continue
                two_col_pages += 1
                left_chars = sum(len(w["text"]) for w in words if w["x1"] <= gutter)
                right_chars = sum(len(w["text"]) for w in words if w["x0"] >= gutter)
                if left_chars >= right_chars:
                    main_is_left_votes += 1
                else:
                    main_is_right_votes += 1
                for w in words:
                    if w["x1"] <= gutter:
                        stream_sides.append("L")
                    elif w["x0"] >= gutter:
                        stream_sides.append("R")
    except Exception:
        return None

    if two_col_pages == 0:
        return {"pages": page_count, "two_column": False, "column_order": None}

    switches = 0
    previous = None
    first_side = None
    for side in stream_sides:
        if side == previous:
            continue
        if first_side is None:
            first_side = side
        if previous is not None:
            switches += 1
        previous = side

    # The main column is the one holding more text, which is the column a parser should read first.
    main_side = "L" if main_is_left_votes >= main_is_right_votes else "R"
    if switches >= 3:
        order = "interleaved"
    elif first_side is not None and first_side != main_side:
        order = "sidebar_first"
    else:
        order = "main_first"
    return {"pages": page_count, "two_column": True, "column_order": order, "two_column_pages": two_col_pages}


def _page_gutter(words: List[Dict[str, Any]], width: float) -> Optional[float]:
    """
    Finds a vertical band of the page that no word crosses, with text on both sides of it.
    That band is the gutter between two columns. A single-column page has no such band,
    because lines run across the middle of the page.
    """
    if not words:
        return None
    size = int(width) + 2
    covered = [False] * size
    for w in words:
        for x in range(max(0, int(w["x0"])), min(size, int(w["x1"]) + 1)):
            covered[x] = True
    min_band = max(18, int(0.08 * width))
    lo, hi = int(0.15 * width), int(0.85 * width)
    best: Optional[Tuple[int, int]] = None
    x = lo
    while x < hi:
        if covered[x]:
            x += 1
            continue
        start = x
        while x < hi and not covered[x]:
            x += 1
        end = x
        if end - start >= min_band and (best is None or end - start > best[1] - best[0]):
            best = (start, end)
    if best is None:
        return None
    start, end = best
    left_tops = {round(w["top"]) for w in words if w["x1"] <= start}
    right_tops = {round(w["top"]) for w in words if w["x0"] >= end}
    if len(left_tops) < 4 or len(right_tops) < 4:
        return None
    return (start + end) / 2.0


def _pdf_top_bottom_text(file_bytes: bytes) -> Tuple[str, str]:
    """Text found in the top and bottom 6% of PDF pages (where headers and footers sit)."""
    try:
        import pdfplumber
        top_parts, bottom_parts = [], []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                height = float(page.height or 0)
                if height <= 0:
                    continue
                for w in page.extract_words() or []:
                    if w["top"] < 0.06 * height:
                        top_parts.append(w["text"])
                    elif w["bottom"] > 0.94 * height:
                        bottom_parts.append(w["text"])
        return " ".join(top_parts), " ".join(bottom_parts)
    except Exception:
        return "", ""


def _has_flattened_skill_table(file_bytes: bytes) -> bool:
    """
    A ruled grid with one skill per cell. A parser reading in file order gets each row as one
    run of words with nothing between the skills. A "Category | a, b, c" table keeps its commas
    and is not flagged.
    """
    try:
        import pdfplumber
        mapping = load_synonym_map()
        vocab = _vocabulary(mapping)
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                for table in page.find_tables():
                    grid_rows = skill_cells = 0
                    for row in table.extract() or []:
                        cells = [c.strip() for c in row if c and c.strip()]
                        if len(cells) < 2 or any(len(c.split()) > 4 or re.search(r"[,;|\u2022\u00b7]", c)
                                                 for c in cells):
                            continue
                        grid_rows += 1
                        skill_cells += sum(1 for c in cells if _terms_in_requirement(c, vocab, mapping))
                    if grid_rows >= 2 and skill_cells >= 3:
                        return True
    except Exception:
        return False
    return False


# ---------- DOCX inspection (python-docx) ----------

def _docx_inspection(file_bytes: bytes) -> Dict[str, Any]:
    info: Dict[str, Any] = {"header_text": "", "footer_text": "", "textbox": False,
                            "multi_column": False, "table_count": 0}
    try:
        import docx
        from docx.oxml.ns import qn

        doc = docx.Document(io.BytesIO(file_bytes))
        for section in doc.sections:
            info["header_text"] += " ".join(p.text for p in section.header.paragraphs)
            info["footer_text"] += " ".join(p.text for p in section.footer.paragraphs)
            cols = section._sectPr.find(qn("w:cols"))
            if cols is not None:
                num = cols.get(qn("w:num"))
                if num is not None and num.isdigit() and int(num) > 1:
                    info["multi_column"] = True
        body = doc.element.body
        info["textbox"] = bool(body.findall(".//" + qn("w:txbxContent")))
        info["table_count"] = len(doc.tables)
    except Exception:
        pass
    return info


# ---------- main entry ----------

def _body_text(text: str, layout: Dict[str, Any]) -> str:
    """Extracted text without the lines that came from DOCX headers and footers."""
    skip = set(layout.get("header_lines") or []) | set(layout.get("footer_lines") or [])
    if not skip:
        return text
    return "\n".join(ln for ln in text.split("\n") if ln.strip() not in skip)


def analyze_parse_readability(file_bytes: bytes, filename: str = "resume.pdf",
                              extracted: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Scores how cleanly a resume file's text can be read, with the extracted text for review.
    Pass `extracted` (a DocumentParser result for the same file) to avoid parsing it twice.
    """
    if not file_bytes:
        return {"success": False, "error": "Empty file payload provided.", "filename": filename}

    if extracted is None:
        extracted = DocumentParser.extract_text_from_bytes(file_bytes, filename)
    if not extracted.get("success") and not extracted.get("no_text"):
        return {"success": False, "error": extracted.get("error", "Extraction failed."), "filename": filename}

    ext = os.path.splitext(filename)[1].lower() if filename else ".pdf"
    text: str = extracted.get("text", "")
    parser_layout: Dict[str, Any] = extracted.get("layout") or {}
    normalization: Dict[str, int] = extracted.get("normalization") or {}
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    findings: List[Dict[str, Any]] = []
    layout: Dict[str, Any] = {}

    # 1. Text layer
    if ext == ".pdf":
        layout = _pdf_layout(file_bytes) or {}
        scanned_pages = parser_layout.get("scanned_pages") or []
        if scanned_pages and len(text) >= 50:
            findings.append(_finding(
                "no_text_layer", "critical", "Scanned pages (no selectable text)",
                f"{len(scanned_pages)} page(s) are images with no text layer. InterviewIQ read them with OCR, "
                "but most applicant tracking systems do not run OCR and will see nothing there.",
                "Export the resume from your editor as a text PDF (not a photo or scan), then upload again.",
                ""))
        elif len(text) < 50:
            findings.append(_finding(
                "no_text_layer", "critical", "Almost no text extracted",
                "The PDF has little or no selectable text, so it is probably a scan or an image.",
                "Export the resume from your editor as a text PDF (not a photo or scan), then upload again.",
                text[:80]))
        if _has_flattened_skill_table(file_bytes):
            findings.append(_finding(
                "skills_table_flattened", "critical", "Skills table flattened",
                "Skills sit in a grid of table cells. InterviewIQ reads the cells separately, but many applicant "
                "tracking systems run each row together, so the skills merge into one string.",
                "Write skills as comma-separated lines under a Skills heading.", ""))
        if layout.get("column_order") == "interleaved":
            findings.append(_finding(
                "column_order", "critical", "Reading order scrambled by columns",
                "Text from the side-by-side columns is interleaved in the file. InterviewIQ reads each column "
                "separately, but many applicant tracking systems read in file order and mix lines from both columns.",
                "Use a single-column layout, or put the main column first in the file.", ""))
        elif layout.get("column_order") == "sidebar_first":
            findings.append(_finding(
                "column_order", "critical", "Reading order scrambled by columns",
                "In the file, the narrow sidebar comes before the main column. InterviewIQ reads each column "
                "separately, but many applicant tracking systems read in file order, so contact details or skills "
                "can land inside the work history.",
                "Use a single-column layout, or write the main column first in the file.", ""))
        elif layout.get("two_column"):
            # Main column first: content order is fine, so no finding (matches the published rubric).
            pass
    else:
        docx_info = _docx_inspection(file_bytes) if ext in (".docx", ".doc") else {}
        if docx_info.get("multi_column"):
            findings.append(_finding(
                "multi_column_section", "warning", "Multi-column section",
                "The document is set to more than one column, which many parsers read out of order.",
                "Switch the section back to a single column.", ""))
        if docx_info.get("textbox"):
            findings.append(_finding(
                "text_box", "warning", "Text box content",
                "Some text is in a text box. Parsers often skip text boxes, so that content can disappear.",
                "Move text from text boxes into normal paragraphs.", ""))
        if docx_info.get("table_count"):
            findings.append(_finding(
                "table_layout", "info", "Tables in the layout",
                f"{docx_info['table_count']} table(s) found. Check that each cell reads in the right order.",
                "Prefer plain paragraphs and tabs for layout where you can.", ""))
        layout = {"pages": extracted.get("page_count", 1), "two_column": docx_info.get("multi_column", False)}

    # 2. Name
    name, name_problem = _find_name(lines)
    if name_problem == "merged":
        findings.append(_finding(
            "name_merged", "critical", "Name merged into one word",
            "The first line looks like one long capitalised word, so the parser cannot split the name.",
            "Put the name on its own line with a space between first and last name.", lines[0] if lines else ""))
    elif name_problem == "not_found":
        findings.append(_finding(
            "name_not_found", "critical", "Name not found",
            "No line near the top looks like a person's name. Names in images or headers are often missed.",
            "Put your full name as plain text at the top of the first page.", " | ".join(lines[:3])))

    # 3. Contact details in the body (DOCX header and footer lines are read too, but kept apart here)
    body = _body_text(text, parser_layout)
    body_emails = EMAIL_PATTERN.findall(body)
    body_phones = _real_phones(body)
    if not body_emails and not body_phones:
        header_footer = ""
        if ext == ".pdf":
            top, bottom = _pdf_top_bottom_text(file_bytes)
            header_footer = f"{top} {bottom}"
        else:
            info = _docx_inspection(file_bytes)
            header_footer = f"{info.get('header_text', '')} {info.get('footer_text', '')}"
        if EMAIL_PATTERN.search(header_footer) or PHONE_PATTERN.search(header_footer):
            findings.append(_finding(
                "contact_in_header_footer", "warning", "Contact details in a header or footer",
                "Your email or phone sits in the header or footer, and many parsers skip those areas.",
                "Move contact details into the body of the first page.", ""))
        else:
            findings.append(_finding(
                "contact_missing", "warning", "No contact details found",
                "No email or phone number was found in the body of the resume.",
                "Add an email address and phone number near the top.", ""))
    elif ext == ".pdf":
        top, bottom = _pdf_top_bottom_text(file_bytes)
        if (EMAIL_PATTERN.search(top + " " + bottom) or PHONE_PATTERN.search(top + " " + bottom)) and not (
                EMAIL_PATTERN.search(text.split("\n", 1)[0] if text else "")):
            findings.append(_finding(
                "contact_in_header_footer", "warning", "Contact details in a header or footer",
                "Some contact details sit in the header or footer, which many parsers skip.",
                "Move contact details into the body of the first page.", ""))

    # 4. Sections
    sections = _detect_sections(lines)
    missing = [s for s in REQUIRED_SECTIONS if s not in sections]
    if missing:
        findings.append(_finding(
            "missing_headings", "warning", "Missing standard section headings",
            "No recognisable heading for: " + ", ".join(missing) + ".",
            "Use plain headings such as Experience, Education and Skills.", ""))

    # 5. Dates
    if _has_year_only_range(sections.get("experience", [])):
        findings.append(_finding(
            "ambiguous_dates", "warning", "Ambiguous date format",
            "An experience entry uses only years (for example 2019 - 2021), so the start and end months are unknown.",
            "Write dates as month and year, for example 03/2019 - 02/2021.", ""))

    # 6. Symbols and characters. The parser removes icon glyphs and straightens quotes, and counts
    # what it removed, so these findings describe the original file.
    junk_count = len(PUA_OR_REPLACEMENT.findall(text)) + int(normalization.get("icon_glyphs", 0))
    if junk_count:
        findings.append(_finding(
            "icon_glyphs", "warning", "Icon bullets turned into junk characters",
            f"{junk_count} icon or unknown character(s) were extracted as symbols.",
            "Replace icon fonts and decorative bullets with plain text bullets.", ""))
    if GLUED_DASH.search(text):
        findings.append(_finding(
            "dash_separators", "info", "Dashes used as separators",
            "Dashes with no spaces around them can join two words into one token.",
            "Add a space on each side of the dash.", ""))
    if SMART_QUOTES.search(text) or int(normalization.get("smart_quotes", 0)):
        findings.append(_finding(
            "smart_quotes", "info", "Curly quotes detected",
            "Curly quotes are usually harmless but some older systems mangle them.",
            "Use straight quotes if you notice odd characters.", ""))

    # Score
    penalty = sum(SEVERITY_PENALTY[f["severity"]] for f in findings)
    score = max(0, 100 - penalty)
    if score >= BAND_CLEAN:
        band = "reads_cleanly"
    elif score >= BAND_MINOR:
        band = "minor_issues"
    else:
        band = "fix_first"

    counts = {sev: sum(1 for f in findings if f["severity"] == sev) for sev in SEVERITY_PENALTY}
    return {
        "success": True,
        "filename": filename,
        "file_type": ext,
        "score": score,
        "band": band,
        "counts": counts,
        "findings": findings,
        "recruiter": recruiter_flags(text, file_bytes, ext),  # shown separately; never scored
        "extracted": {
            "text": text,
            "name": name,
            "emails": sorted(set(EMAIL_PATTERN.findall(text))),
            "phones": sorted(set(p.strip() for p in _real_phones(text))),
            "sections": {k: len(v) for k, v in sections.items()},
        },
        "layout": layout,
    }
