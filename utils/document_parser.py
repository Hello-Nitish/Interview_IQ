"""
utils/document_parser.py
Document ingestion and text extraction for InterviewIQ.

PDF: layout-aware extraction (utils/pdf_text.py) with per-page quality scoring and fallback to
pypdfium2 and pdfminer; optional OCR for pages without a text layer (utils/ocr.py).
DOCX: body in document order, including text boxes, headers, footers and list bullets.
TXT / MD: decoded with UTF-8 and Latin-1 fallbacks.

Every result has the same keys. On success, 'layout' describes how the text was obtained and
'normalization' counts what cleaning removed, so the readability check can still report the
original file's problems (icon glyphs, curly quotes).
"""

from utils.markup_text import html_text, odt_text, rtf_text
import io
import os
import re
import unicodedata
from typing import Any, Dict, List, Tuple

MAX_PDF_PAGES = 30

ZERO_WIDTH = re.compile("[\u00ad\u200b\u200c\u200d\u2060\ufeff]")
ICON_GLYPH = re.compile("[\ue000-\uf8ff\ufffd]")
# pdfminer writes "(cid:127)" for a glyph with no Unicode mapping (bullets, icons in some fonts).
UNMAPPED_GLYPH = re.compile(r"\(cid:\d+\)")
SMART_QUOTE_MAP = {"\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2018": "'", "\u2019": "'", "\u201a": "'"}
BULLET_CHARS = "\u2022\u25cf\u25aa\u25a0\u25e6\u25cb\u25c6\u25c7\u25ba\u25b6\u27a4\u27a2\u2713\u2714\u2610\u25ab\u2023\u2043\u2219\u00b7*\u2013\u2014"
LEADING_BULLET = re.compile(r"^[ \t]*[" + re.escape(BULLET_CHARS) + r"][ \t]*", re.MULTILINE)
INLINE_SEPARATOR = re.compile(r"[ \t]+[\u2022\u25cf\u25aa\u00b7\u2219][ \t]+")
# The lookbehind stops the search restarting inside a long run of letters (quadratic time).
LINE_WRAP_HYPHEN = re.compile(r"(?<![A-Za-z])([A-Za-z]{2,})-\n[ \t]*([a-z]{2,})")
PAGE_NUMBER_LINE = re.compile(r"^(?:page\s*)?\d{1,3}(?:\s*(?:of|/)\s*\d{1,3})?$", re.IGNORECASE)
MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def _result(success: bool, filename: str, ext: str, text: str = "", page_count: int = 0,
            error: str = "", layout: Dict[str, Any] = None, normalization: Dict[str, int] = None,
            warnings: List[str] = None) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "success": success,
        "filename": filename,
        "file_type": ext,
        "text": text,
        "page_count": page_count,
        "word_count": len(text.split()) if text else 0,
        "char_count": len(text),
        "layout": layout or {},
        "normalization": normalization or {},
        "warnings": warnings or [],
    }
    if error:
        out["error"] = error
    return out


MARKUP_READERS = {".html": html_text, ".htm": html_text, ".rtf": rtf_text, ".odt": odt_text}

class DocumentParser:
    """Document parser for candidate resumes and job descriptions."""

    @classmethod
    def extract_text_from_bytes(cls, file_bytes: bytes, filename: str = "document.pdf") -> Dict[str, Any]:
        """
        Extracts clean, normalized text from raw bytes based on file extension.
        Returns success, text, counts, page_count, layout, normalization and warnings.
        """
        ext = os.path.splitext(filename)[1].lower() if filename else ".pdf"
        if not file_bytes:
            return _result(False, filename, ext, error="Empty file payload provided.")
        if ext == ".doc":
            return _result(False, filename, ext, error=(
                "Legacy .doc files are not supported. Save the file as .docx or PDF and upload it again."))

        try:
            warnings: List[str] = []
            if ext == ".pdf":
                text, page_count, layout = cls._extract_pdf(file_bytes)
                warnings.extend(layout.get("warnings", []))
            elif ext == ".docx":
                text, page_count, layout = cls._extract_docx(file_bytes)
            elif ext in MARKUP_READERS:
                text, page_count = MARKUP_READERS[ext](file_bytes), 1
                layout = {"engine": ext[1:]}
            else:
                text, page_count = cls._extract_plaintext(file_bytes)
                layout = {"engine": "plaintext"}

            clean_text, stats = cls._normalize_with_stats(text)
            if not clean_text:
                if ext == ".pdf" and layout.get("scanned_pages"):
                    out = _result(False, filename, ext, page_count=page_count, layout=layout, error=(
                        "This PDF is a scanned image with no selectable text. Export the resume from your "
                        "editor as a text PDF, or install the OCR extra (requirements-ocr.txt) to read scans."))
                else:
                    out = _result(False, filename, ext, page_count=page_count, layout=layout,
                                  error="No readable text was found in this file.")
                out["no_text"] = True  # the file opened but holds no text (blank or scanned)
                return out
            return _result(True, filename, ext, clean_text, page_count, layout=layout,
                           normalization=stats, warnings=warnings)
        except ValueError as e:
            return _result(False, filename, ext, error=str(e))
        except Exception as e:
            from utils.pdf_text import PASSWORD_MESSAGE, is_password_error
            if ext == ".pdf" and is_password_error(e):
                return _result(False, filename, ext, error=PASSWORD_MESSAGE)
            return _result(False, filename, ext, error=f"Failed to extract document contents: {str(e)}")

    # ---------- PDF ----------

    @classmethod
    def _extract_pdf(cls, file_bytes: bytes) -> Tuple[str, int, Dict[str, Any]]:
        """Layout-aware extraction; OCR for pages with no text layer when the OCR extra is installed."""
        from utils.pdf_text import extract_pdf

        result = extract_pdf(file_bytes, max_pages=MAX_PDF_PAGES)
        layout: Dict[str, Any] = {
            "engine": "layout",
            "pages": result["pages"],
            "scanned_pages": result["scanned_pages"],
            "two_column_pages": result["two_column_pages"],
            "header_text": result["header_text"],
            "footer_text": result["footer_text"],
            "ocr_used": False,
            "warnings": [],
        }
        if result["truncated"]:
            layout["warnings"].append(f"Only the first {MAX_PDF_PAGES} pages were read.")

        page_texts = list(result["page_texts"])
        scanned = result["scanned_pages"]
        if scanned:
            from utils.ocr import mean_confidence, ocr_available, ocr_pdf_pages
            if ocr_available():
                ocr = ocr_pdf_pages(file_bytes, scanned)
                for index, page in ocr.items():
                    page_texts[index] = page["text"]
                    result["pages"][index]["engine"] = "ocr"
                    result["pages"][index]["ocr_confidence"] = page["confidence"]
                layout["ocr_used"] = any(p.get("boxes") for p in ocr.values())
                layout["ocr_confidence"] = mean_confidence(ocr)
                if layout["ocr_used"]:
                    layout["warnings"].append(
                        f"{len(scanned)} page(s) had no text layer and were read with OCR. "
                        "Check the extracted text: OCR can miss or misread lines.")
            else:
                layout["warnings"].append(
                    f"{len(scanned)} page(s) had no text layer (scanned image) and could not be read.")

        engines = {p["engine"] for p in result["pages"]}
        layout["engine"] = "+".join(sorted(engines)) if engines else "layout"
        text = "\n\n".join(t for t in page_texts if t and t.strip())
        return text, max(1, result["page_count"]), layout

    # ---------- DOCX ----------

    @classmethod
    def _extract_docx(cls, file_bytes: bytes) -> Tuple[str, int, Dict[str, Any]]:
        """
        Walks the body in document order, so tables sit where they are in the file. Also reads
        text boxes (skipping Word's duplicate fallback copies), list bullets, and headers and
        footers (each distinct line once; page numbers dropped).
        """
        import docx

        doc = docx.Document(io.BytesIO(file_bytes))
        body_parts = cls._docx_blocks(doc.element.body, doc)
        textboxes = len(doc.element.body.xpath(".//w:txbxContent"))

        header_lines: List[str] = []
        footer_lines: List[str] = []
        seen = set()
        for section in doc.sections:
            for part, bucket in ((section.header, header_lines), (section.footer, footer_lines)):
                try:
                    lines = cls._docx_blocks(part._element, doc)
                except Exception:
                    lines = []
                for line in lines:
                    if line in seen or PAGE_NUMBER_LINE.match(line.strip()):
                        continue
                    seen.add(line)
                    bucket.append(line)

        parts = header_lines + body_parts + footer_lines
        layout = {
            "engine": "docx",
            "text_boxes": textboxes,
            "tables": len(doc.tables),
            "header_text": " ".join(header_lines),
            "footer_text": " ".join(footer_lines),
            "header_lines": header_lines,
            "footer_lines": footer_lines,
        }
        return "\n\n".join(parts).strip(), 1, layout

    @classmethod
    def _docx_blocks(cls, container, doc) -> List[str]:
        from docx.oxml.ns import qn
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        parts: List[str] = []
        for child in container.iterchildren():
            if child.tag == qn("w:p"):
                p = Paragraph(child, doc)
                val = p.text.strip()
                if val:
                    style_name = p.style.name if p.style is not None else ""
                    is_list = bool(child.xpath("./w:pPr/w:numPr")) or "List" in style_name
                    if style_name.startswith("Heading 1"):
                        parts.append(f"# {val}")
                    elif style_name.startswith("Heading 2"):
                        parts.append(f"## {val}")
                    elif style_name.startswith("Heading 3"):
                        parts.append(f"### {val}")
                    elif is_list:
                        parts.append(f"- {val}")
                    else:
                        parts.append(val)
                # Text boxes anchored in this paragraph. mc:Fallback holds a duplicate VML copy.
                for box in child.iter(qn("w:txbxContent")):
                    if any(a.tag == MC_FALLBACK for a in box.iterancestors()):
                        continue
                    parts.extend(cls._docx_blocks(box, doc))
            elif child.tag == qn("w:tbl"):
                table = Table(child, doc)
                for row in table.rows:
                    cells = []
                    seen_cells = set()
                    for cell in row.cells:
                        key = id(cell._tc)  # merged cells repeat the same element; emit once
                        if key in seen_cells:
                            continue
                        seen_cells.add(key)
                        text = cell.text.strip()
                        if text:
                            cells.append(text)
                    if cells:
                        parts.append(" | ".join(cells))
        return parts

    # ---------- plain text ----------

    @classmethod
    def _extract_plaintext(cls, file_bytes: bytes) -> tuple:
        """Decodes text/markdown bytes: UTF-16 by its byte-order mark, then UTF-8, Windows-1252, Latin-1."""
        encodings = ("utf-8-sig", "cp1252", "latin-1")
        if file_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
            encodings = ("utf-16",) + encodings
        for enc in encodings:
            try:
                return file_bytes.decode(enc), 1
            except UnicodeDecodeError:
                continue
        return file_bytes.decode("utf-8", errors="ignore"), 1

    # ---------- normalization ----------

    @classmethod
    def _normalize_with_stats(cls, text: str) -> Tuple[str, Dict[str, int]]:
        """
        Cleans extracted text and counts what was changed:
        ligatures and full-width forms (NFKC), soft hyphens and zero-width characters, icon-font
        glyphs, curly quotes, bullet glyphs (become '- '), inline dot separators (become ' | '),
        words split across lines, and whitespace.
        """
        stats = {"icon_glyphs": 0, "smart_quotes": 0, "bullets": 0, "rejoined_words": 0}
        if not text:
            return "", stats
        clean = text.replace("\x00", "").replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
        stats["icon_glyphs"] = len(ICON_GLYPH.findall(clean)) + len(UNMAPPED_GLYPH.findall(clean))
        clean = ICON_GLYPH.sub("", clean)
        # A line that starts with an unmapped glyph almost always starts with a bullet.
        clean = re.sub(r"(?m)^([ \t]*)\(cid:\d+\)[ \t]*", r"\1- ", clean)
        clean = UNMAPPED_GLYPH.sub("", clean)
        clean = ZERO_WIDTH.sub("", clean)
        clean = unicodedata.normalize("NFKC", clean)
        # Collapsed first: the patterns below take quadratic time on a long run of spaces.
        clean = re.sub(r"[ \t]+", " ", clean)
        stats["smart_quotes"] = sum(clean.count(q) for q in SMART_QUOTE_MAP)
        for curly, straight in SMART_QUOTE_MAP.items():
            clean = clean.replace(curly, straight)
        stats["bullets"] = len(LEADING_BULLET.findall(clean))
        clean = LEADING_BULLET.sub("- ", clean)
        clean = INLINE_SEPARATOR.sub(" | ", clean)
        stats["rejoined_words"] = len(LINE_WRAP_HYPHEN.findall(clean))
        clean = LINE_WRAP_HYPHEN.sub(r"\1\2", clean)
        clean = re.sub(r" *\n *", "\n", clean)
        clean = re.sub(r"\n{3,}", "\n\n", clean)
        return clean.strip(), stats
