"""
utils/pdf_text.py
Layout-aware PDF text extraction for resumes and job descriptions.

Why this exists: pdfplumber's default extract_text() joins glyphs closer than a fixed 3 pt, which
glues words together in PDFs that position each word without a space character (LaTeX, many
design tools), reads side-by-side columns line by line (so sidebar skills land inside the work
history), and leaves letter-spaced headings as 'S U M M A R Y'. This module rebuilds words and
lines from glyph positions with spacing measured relative to the font size, detects columns,
keeps table cells together, and drops repeated page headers, footers and page numbers.

Each page is scored for text quality. When the layout result scores poorly, pypdfium2 and
pdfminer are tried for that page and the best-scoring text is kept. Pages without a text layer
are reported so the caller can run OCR (see utils/ocr.py).
"""

from __future__ import annotations

import io
import re
import statistics
from typing import Any, Dict, List, Optional, Tuple

WORD_GAP_EM = 0.1         # a gap wider than 0.1 em between glyphs starts a new word
LINE_TOL_EM = 0.45        # glyphs whose vertical centres are this close share a line
LETTER_RUN_MIN = 3        # at least three single-character tokens in a row = letter-spaced text
LETTER_WORD_GAP = 1.6     # inside a letter-spaced run, a gap this many times the median splits words
EDGE_BAND = 0.08          # top and bottom 8% of a page hold running headers and footers
GOOD_QUALITY = 0.85       # layout text at or above this score is used without trying other engines
SCAN_MIN_CHARS = 10       # a page with fewer glyphs than this has no usable text layer

PAGE_NUMBER = re.compile(r"^(?:page\s*)?\d{1,3}(?:\s*(?:of|/)\s*\d{1,3})?$", re.IGNORECASE)
DATE_LIKE = re.compile(
    r"^(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*)?(?:19|20)\d{2}"
    r"|^(?:present|current|now)$|^\d{1,2}/(?:19|20)?\d{2}", re.IGNORECASE)
LONE_LETTERS_OK = {"a", "i", "&", "-", "|", "\u2022", "\u00b7", "/"}
PASSWORD_MESSAGE = "This PDF is password-protected. Remove the password and upload it again."


def is_password_error(error: BaseException) -> bool:
    """
    pdfminer raises PDFPasswordIncorrect with an empty message, and pdfplumber wraps it in
    PdfminerException, so the wrapped argument's type name is checked as well.
    """
    parts = [type(error).__name__, str(error)] + [type(a).__name__ for a in getattr(error, "args", ())]
    text = " ".join(parts).lower()
    return "password" in text or "encrypt" in text


# ---------- glyphs to words to lines ----------

def _page_chars(page) -> List[Dict[str, Any]]:
    try:
        page = page.dedupe_chars(tolerance=1)  # some PDFs draw bold text twice
    except Exception:
        pass
    width, height = float(page.width), float(page.height)
    out = []
    for c in page.chars:
        text = c.get("text") or ""
        if not text or not c.get("upright", True):
            continue
        if c["x1"] < 0 or c["x0"] > width or c["bottom"] < 0 or c["top"] > height:
            continue
        size = float(c.get("size") or (c["bottom"] - c["top"]) or 10.0)
        out.append({"text": text, "x0": float(c["x0"]), "x1": float(c["x1"]),
                    "top": float(c["top"]), "bottom": float(c["bottom"]), "size": max(size, 1.0)})
    return out


def _group_lines(chars: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Clusters glyphs into visual lines by vertical centre, tolerance relative to font size."""
    lines: List[Dict[str, Any]] = []
    for c in sorted(chars, key=lambda ch: ((ch["top"] + ch["bottom"]) / 2.0, ch["x0"])):
        mid = (c["top"] + c["bottom"]) / 2.0
        placed = False
        for line in reversed(lines[-4:]):
            if abs(mid - line["mid"]) <= LINE_TOL_EM * max(c["size"], line["size"]):
                line["chars"].append(c)
                line["size"] = max(line["size"], c["size"])
                placed = True
                break
        if not placed:
            lines.append({"mid": mid, "size": c["size"], "chars": [c]})
    return [ln["chars"] for ln in lines]


def _words_from_line(chars: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Splits one visual line into words using gaps measured in ems, not fixed points."""
    words: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    prev = None
    for c in sorted(chars, key=lambda ch: ch["x0"]):
        if c["text"].isspace():
            current, prev = None, c
            continue
        if current is not None and prev is not None and not prev["text"].isspace():
            gap = c["x0"] - prev["x1"]
            size = max(c["size"], prev["size"])
            if gap > WORD_GAP_EM * size or gap < -0.5 * size:
                current = None
        if current is None:
            current = {"text": "", "x0": c["x0"], "x1": c["x1"], "top": c["top"],
                       "bottom": c["bottom"], "size": c["size"]}
            words.append(current)
        current["text"] += c["text"]
        current["x1"] = max(current["x1"], c["x1"])
        current["top"] = min(current["top"], c["top"])
        current["bottom"] = max(current["bottom"], c["bottom"])
        current["size"] = max(current["size"], c["size"])
        prev = c
    return _merge_letter_spacing(words)


def _merge_letter_spacing(words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Joins letter-spaced text ('S U M M A R Y') back into words, keeping real word breaks."""
    out: List[Dict[str, Any]] = []
    i = 0
    while i < len(words):
        j = i
        while j < len(words) and len(words[j]["text"]) == 1 and words[j]["text"].isalnum():
            j += 1
        if j - i >= LETTER_RUN_MIN:
            run = words[i:j]
            gaps = [run[k + 1]["x0"] - run[k]["x1"] for k in range(len(run) - 1)]
            median = statistics.median(gaps) if gaps else 0.0
            group = [run[0]]
            for k in range(1, len(run)):
                if median > 0 and gaps[k - 1] > LETTER_WORD_GAP * median:
                    out.append(_join_words(group))
                    group = []
                group.append(run[k])
            out.append(_join_words(group))
            i = j
        else:
            out.append(words[i])
            i += 1
    return out


def _join_words(group: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {"text": "".join(w["text"] for w in group), "x0": group[0]["x0"], "x1": group[-1]["x1"],
            "top": min(w["top"] for w in group), "bottom": max(w["bottom"] for w in group),
            "size": max(w["size"] for w in group)}


def _make_line(words: List[Dict[str, Any]]) -> Dict[str, Any]:
    words = sorted(words, key=lambda w: w["x0"])
    return {"words": words, "x0": words[0]["x0"], "x1": max(w["x1"] for w in words),
            "top": min(w["top"] for w in words), "bottom": max(w["bottom"] for w in words),
            "size": max(w["size"] for w in words), "text": " ".join(w["text"] for w in words)}


# ---------- columns ----------

def _find_gutter(words: List[Dict[str, Any]], width: float) -> Optional[float]:
    """
    A vertical band that no word crosses, with real text on both sides. Rejects bands whose
    narrow side is only dates (right-aligned dates are not a second column).
    """
    if len(words) < 8 or width <= 0:
        return None
    min_band = max(14.0, 0.05 * width)
    lo, hi = 0.15 * width, 0.85 * width
    # Merge the words' horizontal extents, then take the widest uncovered stretch inside [lo, hi].
    spans = sorted((w["x0"], w["x1"]) for w in words)
    best: Optional[Tuple[float, float]] = None
    reach = lo
    for x0, x1 in spans + [(hi, hi)]:
        gap_start, gap_end = max(reach, lo), min(x0, hi)
        if gap_end - gap_start >= min_band and (best is None or gap_end - gap_start > best[1] - best[0]):
            best = (gap_start, gap_end)
        reach = max(reach, x1)
    if best is None:
        return None
    start, end = best
    left = [w for w in words if w["x1"] <= start]
    right = [w for w in words if w["x0"] >= end]
    left_rows = {round(w["top"]) for w in left}
    right_rows = {round(w["top"]) for w in right}
    if len(left_rows) < 4 or len(right_rows) < 4:
        return None
    narrow = left if len(left) < len(right) else right
    if len(narrow) < 6:
        return None
    if sum(1 for w in narrow if DATE_LIKE.match(w["text"])) >= 0.5 * len(narrow):
        return None
    return (start + end) / 2.0


def _column_split(lines: List[Dict[str, Any]], width: float, height: float) -> Tuple[float, Optional[float]]:
    """
    Returns (header_cut, gutter). Content above header_cut spans the page (name, contact);
    content below it is split at the gutter. Tries the whole page, then lower starting points.
    """
    words = [w for ln in lines for w in ln["words"]]
    gutter = _find_gutter(words, width)
    if gutter is not None:
        return 0.0, gutter
    # A full-width header is a few lines at most, so only the first lines are tried as cut points.
    cuts = sorted({ln["bottom"] for ln in lines if ln["bottom"] < 0.4 * height})[:15]
    for cut in cuts:
        below = [w for w in words if w["top"] > cut]
        gutter = _find_gutter(below, width)
        if gutter is not None:
            return cut, gutter
    return 0.0, None


def _order_columns(lines: List[Dict[str, Any]], cut: float, gutter: float) -> List[Dict[str, Any]]:
    """Header lines first, then whole columns top to bottom."""
    header = [ln for ln in lines if ln["bottom"] <= cut]
    left_words, right_words = [], []
    for ln in lines:
        if ln["bottom"] <= cut:
            continue
        for w in ln["words"]:
            (left_words if (w["x0"] + w["x1"]) / 2.0 < gutter else right_words).append(w)

    def regroup(words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        rows: Dict[int, List[Dict[str, Any]]] = {}
        for w in words:
            rows.setdefault(id(w.get("_line")), []).append(w)
        return sorted((_make_line(ws) for ws in rows.values()), key=lambda ln: ln["top"])

    left, right = regroup(left_words), regroup(right_words)

    def top_size(col: List[Dict[str, Any]]) -> float:
        return max((ln["size"] for ln in col[:5]), default=0.0)

    def chars(col: List[Dict[str, Any]]) -> int:
        return sum(len(ln["text"]) for ln in col)

    # The column holding the name (largest type near its top) is read first; otherwise the longer one.
    if (top_size(right), chars(right)) > (top_size(left), chars(left)):
        first, second = right, left
    else:
        first, second = left, right
    return header + first + second


# ---------- tables ----------

def _table_lines(page, words: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], set]:
    """Ruled tables with two or more columns become one line per row, cells joined by ' | '."""
    out: List[Dict[str, Any]] = []
    used: set = set()
    try:
        tables = page.find_tables()
    except Exception:
        return out, used
    for table in tables:
        rows = getattr(table, "rows", [])
        if not rows or max((sum(1 for c in r.cells if c) for r in rows), default=0) < 2:
            continue  # a single-cell box is a frame around text, not a table
        for row in rows:
            cells_text = []
            row_words: List[Dict[str, Any]] = []
            for cell in row.cells:
                if not cell:
                    continue
                x0, top, x1, bottom = cell
                inside = [w for w in words if id(w) not in used
                          and x0 - 1 <= (w["x0"] + w["x1"]) / 2.0 <= x1 + 1
                          and top - 1 <= (w["top"] + w["bottom"]) / 2.0 <= bottom + 1]
                if not inside:
                    continue
                inside.sort(key=lambda w: (round(w["top"]), w["x0"]))
                cells_text.append(" ".join(w["text"] for w in inside))
                row_words.extend(inside)
            if not row_words:
                continue
            for w in row_words:
                used.add(id(w))
            line = _make_line(row_words)
            line["text"] = " | ".join(cells_text)
            line["table"] = True
            out.append(line)
    return out, used


# ---------- quality ----------

def text_quality(text: str) -> float:
    """
    0..1 score of how readable extracted text is. Penalises glued words (very long tokens),
    letter-spaced text (many single letters) and replacement or private-use glyphs.
    """
    tokens = re.findall(r"\S+", text or "")
    if not tokens:
        return 0.0
    letters = [re.sub(r"[^A-Za-z]", "", t) for t in tokens]
    letters = [t for t in letters if t]
    if not letters:
        return 0.2
    glued = sum(1 for t in letters if len(t) >= 16) / len(letters)
    singles = sum(1 for t in letters if len(t) == 1 and t.lower() not in LONE_LETTERS_OK) / len(letters)
    junk_chars = sum(1 for ch in text if ch == "\ufffd" or "\ue000" <= ch <= "\uf8ff")
    junk_chars += 8 * len(re.findall(r"\(cid:\d+\)", text))  # unmapped glyph placeholders
    junk = junk_chars / max(1, len(text))
    return max(0.0, min(1.0, 1.0 - 3.0 * glued - 2.0 * singles - 5.0 * junk))


# ---------- page extraction ----------

def _layout_page(page) -> Dict[str, Any]:
    width, height = float(page.width), float(page.height)
    chars = _page_chars(page)
    info: Dict[str, Any] = {"chars": len(chars), "columns": 1, "tables": 0, "lines": [],
                            "has_images": bool(getattr(page, "images", None))}
    if len(chars) < SCAN_MIN_CHARS:
        return info

    raw_lines = []
    for line_chars in _group_lines(chars):
        words = _words_from_line(line_chars)
        if words:
            raw_lines.append(words)
    all_words = [w for ws in raw_lines for w in ws]

    table_lines, used = _table_lines(page, all_words)
    info["tables"] = len({id(t) for t in table_lines})
    lines = []
    for ws in raw_lines:
        rest = [w for w in ws if id(w) not in used]
        if rest:
            line = _make_line(rest)
            for w in rest:
                w["_line"] = line
            lines.append(line)
    for tl in table_lines:
        for w in tl["words"]:
            w["_line"] = tl
        lines.append(tl)
    lines.sort(key=lambda ln: (ln["top"], ln["x0"]))

    cut, gutter = _column_split(lines, width, height)
    if gutter is not None:
        table_ids = {id(t) for t in table_lines}
        if any(id(ln) in table_ids and ln["x0"] < gutter < ln["x1"] for ln in lines):
            gutter = None  # a table spanning both sides means this is not a column layout
    if gutter is not None:
        ordered = _order_columns(lines, cut, gutter)
        info["columns"] = 2
        info["gutter"] = round(gutter, 1)
        info["header_cut"] = round(cut, 1)
    else:
        ordered = lines

    for ln in ordered:
        band = "top" if ln["bottom"] <= EDGE_BAND * height else (
            "bottom" if ln["top"] >= (1 - EDGE_BAND) * height else None)
        info["lines"].append({"text": ln["text"], "band": band})
    return info


def _fallback_page_texts(file_bytes: bytes, index: int) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    try:
        import pypdfium2
        doc = pypdfium2.PdfDocument(file_bytes)
        out.append(("pypdfium2", doc[index].get_textpage().get_text_range() or ""))
    except Exception:
        pass
    try:
        from pdfminer.high_level import extract_text
        from pdfminer.layout import LAParams
        out.append(("pdfminer", extract_text(io.BytesIO(file_bytes), page_numbers=[index],
                                             laparams=LAParams()) or ""))
    except Exception:
        pass
    return out


def extract_pdf(file_bytes: bytes, max_pages: int = 30) -> Dict[str, Any]:
    """
    Extracts text page by page. Returns:
      text, page_count, pages (per-page engine, quality, columns, tables, scanned flag),
      scanned_pages (indexes with no text layer), header_text and footer_text (running heads),
      and two_column_pages.
    Raises ValueError for encrypted files.
    """
    import pdfplumber

    try:
        pdf = pdfplumber.open(io.BytesIO(file_bytes))
        _ = len(pdf.pages)
    except Exception as e:
        if is_password_error(e):
            raise ValueError(PASSWORD_MESSAGE)
        raise

    pages_out: List[Dict[str, Any]] = []
    page_lines: List[List[Dict[str, Any]]] = []
    with pdf:
        page_count = len(pdf.pages)
        for index, page in enumerate(pdf.pages[:max_pages]):
            try:
                info = _layout_page(page)
            except Exception:
                info = {"chars": 0, "columns": 1, "tables": 0, "lines": [], "has_images": False,
                        "layout_error": True}
            page_lines.append(info["lines"])
            pages_out.append({"index": index, "chars": info["chars"], "columns": info["columns"],
                              "tables": info["tables"], "engine": "layout",
                              # No glyphs but an image on the page: a scan. No glyphs and no image: blank.
                              "scanned": info["chars"] < SCAN_MIN_CHARS and info["has_images"],
                              "gutter": info.get("gutter")})

    # Running headers and footers: identical edge-band lines on two or more pages are kept once.
    def norm(t: str) -> str:
        return re.sub(r"\d+", "#", t.strip().lower())

    seen_counts: Dict[str, int] = {}
    for lines in page_lines:
        for key in {norm(ln["text"]) for ln in lines if ln["band"]}:
            seen_counts[key] = seen_counts.get(key, 0) + 1
    header_parts, footer_parts = [], []
    kept_once: set = set()
    page_texts: List[str] = []
    for lines in page_lines:
        keep = []
        for ln in lines:
            text = ln["text"].strip()
            if ln["band"]:
                (header_parts if ln["band"] == "top" else footer_parts).append(text)
                if PAGE_NUMBER.match(text):
                    continue
                key = norm(text)
                if seen_counts.get(key, 0) >= 2:
                    if key in kept_once:
                        continue
                    kept_once.add(key)
            keep.append(text)
        page_texts.append("\n".join(keep))

    # Pages whose layout text reads poorly are compared with the other engines.
    for i, text in enumerate(page_texts):
        if pages_out[i]["scanned"]:
            continue
        quality = text_quality(text)
        pages_out[i]["quality"] = round(quality, 3)
        if quality >= GOOD_QUALITY:
            continue
        best_engine, best_text, best_q = "layout", text, quality
        for engine, candidate in _fallback_page_texts(file_bytes, i):
            q = text_quality(candidate)
            if q > best_q + 0.05:
                best_engine, best_text, best_q = engine, candidate, q
        page_texts[i] = best_text
        pages_out[i]["engine"] = best_engine
        pages_out[i]["quality"] = round(best_q, 3)

    return {
        "text": "\n\n".join(t for t in page_texts if t.strip()),
        "page_texts": page_texts,
        "page_count": page_count,
        "pages": pages_out,
        "scanned_pages": [p["index"] for p in pages_out if p["scanned"]],
        "header_text": " ".join(header_parts),
        "footer_text": " ".join(footer_parts),
        "two_column_pages": sum(1 for p in pages_out if p["columns"] == 2),
        "truncated": page_count > max_pages,
    }
