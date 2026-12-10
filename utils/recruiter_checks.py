"""
utils/recruiter_checks.py
Nine things a recruiter may react to that have nothing to do with whether software can read
the file. They are shown next to the parse check and never change any score.

The list follows the red-flag checks published by ATS Verification (see
docs/ATS_REVERSE_ENGINEERING_REPORT.md, section 4.6). Norms differ by country and employer:
a date of birth or a parent's name is common on resumes in some places, so these are flags
to consider, not errors.

Personal values are never copied into the result.
"""

import io
import re
from typing import Any, Dict, List

_PATTERNS = (
    ("date_of_birth", "Date of birth",
     re.compile(r"\b(?:date of birth|d\.o\.b\.?|dob)\b\s*[:\-]?|\bborn on\b", re.IGNORECASE)),
    ("marital_status", "Marital status",
     re.compile(r"\bmarital status\b|^\s*(?:married|unmarried)\s*$", re.IGNORECASE | re.MULTILINE)),
    ("religion", "Religion", re.compile(r"\breligion\s*[:\-]", re.IGNORECASE)),
    ("family_names", "Parent or spouse name",
     re.compile(r"\b(?:father|mother|spouse|husband|wife)(?:['’]s)?\s+name\b", re.IGNORECASE)),
    ("id_numbers", "Government ID number",
     # The PAN shape is matched case-sensitively; the labels are not.
     re.compile(r"(?i:\b(?:aadhaar|aadhar|passport\s*(?:no\b|number)|social security(?:\s+number)?|"
                r"national id|driving licen[cs]e\s*(?:no\b|number))|\bssn\b)|\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("salary", "Salary details",
     re.compile(r"\b(?:current|expected|last[- ]drawn)\s+(?:salary|ctc|compensation)\b|"
                r"\b(?:salary|ctc)\s*[:\-]\s*\S", re.IGNORECASE)),
    ("references_line", "\"References on request\" line",
     re.compile(r"\breferences?\s+(?:(?:are\s+)?available\s+)?(?:up)?on\s+request\b", re.IGNORECASE)),
)
# "I" only when it reads as a pronoun ("I led", "I'm"), so "Level I" and "Phase I" do not count.
_FIRST_PERSON = re.compile(r"\bI(?:'m|'ve|\s+(?=[a-z]))|\b(?:my|My|me|mine)\b")
_NUMERAL_CONTEXT = re.compile(r"\b(?:Level|Phase|Tier|Grade|Part|Class|Stage|Type)\s+I\b", re.IGNORECASE)

ADVICE = {
    "date_of_birth": "Leave it out unless the employer or country expects it.",
    "marital_status": "Usually not needed for a job application.",
    "religion": "Usually not needed, and it can invite bias.",
    "family_names": "Usually not needed for a job application.",
    "id_numbers": "Remove it. Share ID numbers only after an offer, through the employer's own process.",
    "salary": "Keep salary for the conversation with the recruiter.",
    "references_line": "It is assumed. Use the line for something about your work.",
    "photo": "Leave the photo off unless the employer or country expects one.",
    "first_person": "Resume bullets usually start with the verb: \"Led\", not \"I led\".",
}
TOTAL_CHECKS = len(_PATTERNS) + 2  # plus photo and first person


def _flag(fid: str, label: str) -> Dict[str, str]:
    return {"id": fid, "label": label, "advice": ADVICE[fid]}


def has_photo(file_bytes: bytes, ext: str) -> bool:
    """A portrait-sized picture on the first page (PDF) or in the document body (DOCX)."""
    try:
        if ext == ".pdf":
            import pdfplumber
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                page = pdf.pages[0]
                if not (page.chars or []):
                    return False  # a scanned page is one big image, not a photo
                for image in page.images:
                    width = float(image.get("width") or 0)
                    height = float(image.get("height") or 0)
                    # Passport-photo shape and size: bigger than an icon, far smaller than the page.
                    if 50 <= width <= 220 and 50 <= height <= 260 and 0.6 <= width / height <= 1.3:
                        return True
            return False
        if ext == ".docx":
            import docx
            for shape in docx.Document(io.BytesIO(file_bytes)).inline_shapes:
                width, height = shape.width or 0, shape.height or 0
                inch = 914400
                if height and 0.6 * inch <= width <= 3 * inch and 0.6 <= width / height <= 1.3:
                    return True
    except Exception:
        return False  # an unreadable image never fails the parse check
    return False


def recruiter_flags(text: str, file_bytes: bytes = b"", ext: str = "") -> Dict[str, Any]:
    flags: List[Dict[str, str]] = [_flag(fid, label) for fid, label, pattern in _PATTERNS
                                   if pattern.search(text or "")]
    if file_bytes and has_photo(file_bytes, ext):
        flags.append(_flag("photo", "Photo or picture"))
    if _FIRST_PERSON.search(_NUMERAL_CONTEXT.sub("", text or "")):
        flags.append(_flag("first_person", "First-person wording"))
    return {"checked": TOTAL_CHECKS, "flags": flags}
