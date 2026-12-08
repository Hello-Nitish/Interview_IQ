"""
utils/heuristic_extractors.py
Deterministic, evidence-only text extraction used by the offline failsafe paths of the
resume, JD and fit agents.

Rule: a failsafe may only report what is literally present in the input. Anything it cannot
find is returned empty (or marked "Not stated in resume") instead of being invented. The
failsafe runs when no API key/quota is available, so its output is shown to real candidates.
"""

import re
from typing import Dict, List, Optional

BULLET_PREFIX = re.compile(r"^\s*(?:[-*•·>]+|\d+[.)])\s*")
MARKDOWN_HEADING = re.compile(r"^\s*#{1,6}\s*")
SECTION_HEADINGS = {
    "summary": ("summary", "profile", "objective", "about me", "professional summary",
                "career summary", "executive summary", "career objective"),
    "education": ("education", "academic", "academic background", "education & training"),
    "experience": ("experience", "work experience", "employment", "internship", "professional experience",
                   "employment history", "work history"),
    "projects": ("projects", "project experience", "key projects", "academic projects", "selected projects"),
    "skills": ("skills", "technical skills", "core competencies", "competencies", "key skills"),
    "certifications": ("certification", "certifications", "licenses", "courses", "certifications & achievements",
                       "certifications and achievements", "licenses & certifications"),
    "achievements": ("achievements", "awards", "accomplishments", "honours", "honors"),
}
DEGREE_PATTERN = re.compile(
    r"\b(MBA|PGDM|M\.?\s?Tech|B\.?\s?Tech|B\.?\s?E\.?|B\.?\s?Sc|M\.?\s?Sc|BBA|B\.?\s?Com|M\.?\s?Com|"
    r"Bachelor|Master|Ph\.?\s?D|Diploma|High School|Secondary|Senior Secondary|Class XII|Class X)\b",
    re.IGNORECASE,
)
INSTITUTION_PATTERN = re.compile(r"\b(School|University|College|Institute|Academy|Board)\b", re.IGNORECASE)
GRADE_PATTERN = re.compile(
    r"(?:CGPA|GPA)\s*[:\-]?\s*\d+(?:\.\d+)?\s*(?:/\s*\d+(?:\.\d+)?)?|\d+(?:\.\d+)?\s*%|First Class|High Distinction",
    re.IGNORECASE)
YEAR_PATTERN = re.compile(r"\b(19|20)\d{2}\b(?:\s*[-–]\s*(?:(19|20)\d{2}|Present|Current))?")
# Bounded quantifiers (RFC 5321 limits: 64-char local part, 255-char domain).
# Unbounded runs made search quadratic on long lines with no "@".
EMAIL_PATTERN = re.compile(r"[\w.+-]{1,64}@[\w-]{1,255}\.[\w.-]{1,255}")
PHONE_PATTERN = re.compile(r"(?<!\d)(\+?\d[\d\s\-()]{8,}\d)(?!\d)")
LINKEDIN_PATTERN = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/[\w\-/]+", re.IGNORECASE)
GITHUB_PATTERN = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[\w\-/]+", re.IGNORECASE)
YEARS_PATTERN = re.compile(r"(\d{1,2})\s*\+?\s*(?:years|yrs|year)\b", re.IGNORECASE)
NAME_STOP_WORDS = ("resume", "curriculum", "vitae", "cv", "profile", "contact", "summary",
                   "objective", "email", "phone", "linkedin", "github", "portfolio", "address")


def clean_lines(text: str) -> List[str]:
    """Splits text into trimmed lines. Removes BOM, markdown heading markers and blank lines."""
    out = []
    for raw in (text or "").replace("﻿", "").split("\n"):
        line = MARKDOWN_HEADING.sub("", raw).strip()
        if line:
            out.append(line)
    return out


def strip_bullet(line: str) -> str:
    return BULLET_PREFIX.sub("", line).strip()


def _tokens(text: str) -> List[str]:
    return re.findall(r"[a-z0-9+#]+", (text or "").lower())


def skill_in_text(skill: str, text: str) -> bool:
    """Whole-token match. Single-character skills (e.g. 'R') only match an exact token."""
    skill_tokens = _tokens(skill)
    if not skill_tokens:
        return False
    text_tokens = _tokens(text)
    n = len(skill_tokens)
    return any(text_tokens[i:i + n] == skill_tokens for i in range(len(text_tokens) - n + 1))


def requirement_matches(requirement: str, skills: List[str]) -> bool:
    """True when a candidate skill and a JD requirement share a whole-token phrase."""
    req_tokens = _tokens(requirement)
    if not req_tokens:
        return False
    for skill in skills:
        skill_tokens = _tokens(skill)
        if not skill_tokens:
            continue
        if len(skill_tokens) == 1 and len(skill_tokens[0]) < 2:
            if skill_tokens[0] in req_tokens:
                return True
            continue
        if skill_in_text(skill, requirement):
            return True
        if skill_in_text(requirement, skill) and len(req_tokens) <= 3:
            return True
    return False


def extract_contact(text: str) -> Dict[str, str]:
    email = EMAIL_PATTERN.search(text or "")
    phone = PHONE_PATTERN.search(text or "")
    linkedin = LINKEDIN_PATTERN.search(text or "")
    github = GITHUB_PATTERN.search(text or "")
    return {
        "email": email.group(0) if email else "",
        "phone": phone.group(1).strip() if phone else "",
        "linkedin": linkedin.group(0) if linkedin else "",
        "github": github.group(0) if github else "",
    }


def extract_name(lines: List[str]) -> Optional[str]:
    """
    Returns the first line in the header area that looks like a personal name. A header line such
    as 'Priya Sharma | priya@example.com | +91 ...' is tried by its first segment.
    """
    candidates: List[str] = []
    for raw in lines[:4]:
        candidates.append(raw)
        if "|" in raw:
            candidates.append(raw.split("|", 1)[0].strip())
    for line in candidates:
        if len(line) > 40 or "@" in line or any(ch.isdigit() for ch in line):
            continue
        if any(word in line.lower() for word in NAME_STOP_WORDS):
            continue
        tokens = line.split()
        if 2 <= len(tokens) <= 4 and all(re.fullmatch(r"[A-Za-z][A-Za-z.'-]*", t) for t in tokens):
            return line.title() if line.isupper() else line
    return None


def _heading_key(line: str) -> Optional[str]:
    cleaned = line.strip().rstrip(":").strip().lower()
    if len(cleaned) > 40:
        return None
    for key, aliases in SECTION_HEADINGS.items():
        if cleaned in aliases:
            return key
    return None


# Single-word ALL-CAPS headings that close a section. Other single caps tokens (SQL, AWS, GCP)
# are skill content and must stay in the section they appear in.
_CLOSING_SINGLE_WORD_HEADINGS = frozenset({
    "hobbies", "interests", "references", "declaration", "awards",
    "achievements", "publications", "volunteering", "languages",
})


def _closes_section(line: str) -> bool:
    """True for an unrecognised ALL-CAPS line that acts as a heading (not a single acronym)."""
    stripped = line.strip()
    if not stripped or not stripped.isupper() or len(stripped) > 40:
        return False
    words = stripped.split()
    if len(words) >= 2:
        return len(words) <= 4
    return stripped.lower() in _CLOSING_SINGLE_WORD_HEADINGS


def split_sections(lines: List[str]) -> Dict[str, List[str]]:
    """Groups lines under recognised section headings. Unknown headings start an ignored section."""
    sections: Dict[str, List[str]] = {}
    current = None
    for line in lines:
        key = _heading_key(line)
        if key is not None:
            current = key
            sections.setdefault(current, [])
            continue
        if _closes_section(line):
            current = None  # an unrecognised ALL-CAPS heading closes the current section
            continue
        if current is not None:
            sections[current].append(line)
    return sections


def extract_education(lines: List[str], sections: Optional[Dict[str, List[str]]] = None) -> List[Dict[str, str]]:
    """
    One entry per degree/schooling line, taking institution, year and grade from nearby lines.
    Uses the Education section when the resume has one; otherwise short, non-sentence lines only.
    """
    has_section = bool(sections and sections.get("education"))
    if has_section:
        lines = sections["education"]
    entries: List[Dict[str, str]] = []
    for idx, line in enumerate(lines):
        if not DEGREE_PATTERN.search(line):
            continue
        if not has_section and (len(line) > 120 or line.endswith(".")):
            continue
        context = [line] + lines[idx + 1: idx + 3]
        institution = ""
        for ctx in context[1:]:
            if INSTITUTION_PATTERN.search(ctx):
                institution = re.split(r"\s*[|•]\s*", ctx)[0].strip()
                break
        year_match = YEAR_PATTERN.search(" ".join(context))
        grade_match = GRADE_PATTERN.search(" ".join(context))
        entries.append({
            "degree": strip_bullet(line).split("|")[0].strip(),
            "institution": institution,
            "year": year_match.group(0) if year_match else "",
            "grade_or_gpa": grade_match.group(0).strip() if grade_match else "",
        })
    return entries


def extract_skills(text: str, catalog: List[str]) -> List[str]:
    return [skill for skill in catalog if skill_in_text(skill, text or "")]


def extract_years_of_experience(text: str) -> Optional[int]:
    """Largest 'N years' figure in the text, or None when the resume does not state it."""
    values = [int(m.group(1)) for m in YEARS_PATTERN.finditer(text or "") if int(m.group(1)) <= 40]
    return max(values) if values else None


def extract_jd_role(lines: List[str], default: str) -> str:
    """Role from an explicit label ('Job Title: ...', 'Role: ...') or an early title-like line."""
    label = re.compile(r"^\s*(?:job\s*title|role|position|title)\s*[:\-]\s*(.+)$", re.IGNORECASE)
    for line in lines[:8]:
        match = label.match(line)
        if match:
            return match.group(1).strip().rstrip(".")
    skip = re.compile(
        r"^\s*(?:mandatory|preferred|required|nice|skills?|responsibilities|qualifications|tools?|"
        r"technologies|about|location|company|employment)\b", re.IGNORECASE)
    title_words = ("analyst", "engineer", "associate", "consultant", "manager", "specialist",
                   "architect", "designer", "developer", "scientist", "lead", "director")
    for line in lines[:3]:
        if skip.match(line) or "," in line or len(line) > 80:
            continue
        if any(term in line.lower() for term in title_words):
            return line.rstrip(".").strip()
    return default


def extract_jd_company(lines: List[str], default: str) -> str:
    label = re.compile(r"^\s*(?:company|organi[sz]ation|employer)\s*[:\-]\s*(.+)$", re.IGNORECASE)
    for line in lines[:10]:
        match = label.match(line)
        if match:
            return match.group(1).strip().rstrip(".")
    return default


def _split_top_level(text: str, separators: str = ",;|") -> List[str]:
    """Splits on separators that are not inside parentheses, so 'Python (Flask, NumPy)' stays whole."""
    parts, buf, depth = [], [], 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if depth == 0 and ch in separators:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def extract_listed_skills(section_lines: List[str]) -> List[str]:
    """
    Skills the candidate literally lists, e.g. 'Languages: Python, SQL'.
    Splits on top-level commas, semicolons and pipes; keeps short items; removes duplicates.
    """
    items: List[str] = []
    seen = set()
    for line in section_lines:
        body = strip_bullet(line)
        if ":" in body:
            body = body.split(":", 1)[1]  # drop a category label such as 'Languages:'
        for part in _split_top_level(body):
            item = part.strip().rstrip(".").strip()
            if not (1 <= len(item) <= 40) or not any(ch.isalnum() for ch in item):
                continue
            key = item.lower()
            if key not in seen:
                seen.add(key)
                items.append(item)
    return items


MANDATORY_LABEL = re.compile(
    r"^\s*(?:mandatory|required|requirements?|must[- ]have|minimum qualifications|qualifications?|"
    r"what you(?: will)? need)\s*(?:skills?|qualifications?)?\s*[:\-]?\s*(.*)$", re.IGNORECASE)
PREFERRED_LABEL = re.compile(
    r"^\s*(?:preferred|nice[- ]to[- ]have|good[- ]to[- ]have|desirable|bonus|plus)\s*"
    r"(?:skills?|qualifications?|requirements?)?\s*[:\-]?\s*(.*)$", re.IGNORECASE)
OTHER_JD_HEADING = re.compile(
    r"^\s*(?:responsibilities|key responsibilities|about|culture|benefits|location|company|overview|"
    r"what we offer|who we are|role summary|job description|about the role|compensation|salary)\b",
    re.IGNORECASE)
LEADING_CONNECTOR = re.compile(r"^(?:plus|and|or|as well as|including)\s+", re.IGNORECASE)
YEARS_PREFIX = re.compile(r"^\d+\+?\s*(?:years?|yrs?)\s*(?:of\s*)?(?:experience\s*)?(?:in\s*|with\s*)?", re.IGNORECASE)


def _requirement_items(text: str, whole_line: bool) -> List[str]:
    """
    A bullet or sentence under a requirements heading is one requirement (whole_line=True).
    Inline label content such as 'Requirements: Python, SQL, and AWS' is split into items.
    """
    body = strip_bullet(text or "")
    if whole_line:
        candidates = [body]
    else:
        candidates = [seg for part in _split_top_level(body) for seg in re.split(r"\s+and\s+", part)]
    items = []
    for part in candidates:
        item = YEARS_PREFIX.sub("", part.strip()).strip().rstrip(".").strip()
        item = LEADING_CONNECTOR.sub("", item).strip()
        limit = 160 if whole_line else 70
        if 2 <= len(item) <= limit and "@" not in item and any(ch.isalpha() for ch in item):
            items.append(item)
    return items


def extract_jd_requirements(lines: List[str]):
    """
    Returns (mandatory, preferred) as lists of {'requirement', 'context'} taken only from the
    JD's own requirement / preferred labels and the lines beneath them. Nothing is added from a
    built-in list. Context is the source line, so a reader can verify each item.
    """
    mandatory: List[Dict[str, str]] = []
    preferred: List[Dict[str, str]] = []
    seen = {"mandatory": set(), "preferred": set()}
    state = None

    def add(kind: str, text: str, source: str, whole_line: bool):
        target = mandatory if kind == "mandatory" else preferred
        for item in _requirement_items(text, whole_line):
            key = item.lower()
            if key not in seen[kind]:
                seen[kind].add(key)
                target.append({"requirement": item, "context": source[:160]})

    for line in lines:
        m = MANDATORY_LABEL.match(line)
        p = PREFERRED_LABEL.match(line)
        if m:
            state = "mandatory"
            add(state, m.group(1), line, whole_line=False)
            continue
        if p:
            state = "preferred"
            add(state, p.group(1), line, whole_line=False)
            continue
        if OTHER_JD_HEADING.match(line) or _heading_key(line) is not None:
            state = None
            continue
        if state:
            add(state, line, line, whole_line=True)
    return mandatory, preferred
