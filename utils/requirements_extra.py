"""Requirements a bullet list does not cover: prose job descriptions, years and degrees."""
import re
from typing import Any, Dict, List, Optional, Tuple

from utils.heuristic_extractors import skill_in_text
from utils.skill_terms import NEGATED_LINE, find_terms

_CUE = re.compile(r"\b(must|need|required|requires|require|expected|you have|you will have|know|proficient|"
                  r"comfortable|strong|experience|understand)\b", re.IGNORECASE)
_NICE = re.compile(r"\b(plus|nice to have|preferred|bonus|desirable|advantage)\b", re.IGNORECASE)
_YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:years|yrs)\b", re.IGNORECASE)
# What follows these words is a list of things asked for: 'You must know A, B and C'.
_LIST_AFTER = re.compile(r"\b(?:you (?:must|should|will) know|must know|should know|proficient (?:in|with)|"
                         r"skilled in|expertise in|knowledge of|including)\s+([^.;:]+)", re.IGNORECASE)


def _listed(sentence: str) -> List[str]:
    match = _LIST_AFTER.search(sentence)
    if not match:
        return []
    parts = re.split(r",|\band\b|\bor\b", match.group(1))
    return [p.strip() for p in parts if 1 <= len(p.split()) <= 4 and len(p.strip()) > 1]


_DEGREE = re.compile(r"\b(mba|bachelor(?:'s)?|master(?:'s)?|degree|diploma|b\.?\s?tech|b\.?\s?sc|b\.?\s?com)\b",
                     re.IGNORECASE)


def prose_requirements(text: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Reads requirements sentence by sentence. Each keeps its sentence, so it can be checked."""
    mandatory: List[Dict[str, Any]] = []
    preferred: List[Dict[str, Any]] = []
    seen: set = set()
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text or ""):
        sentence = sentence.strip()
        nice = bool(_NICE.search(sentence))
        if not sentence or not (nice or _CUE.search(sentence)):
            continue
        target = preferred if nice else mandatory
        items = [{"requirement": t} for t in _listed(sentence)]
        items += [{"requirement": t} for t in find_terms(sentence)
                  if not any(t.lower() in i["requirement"].lower() for i in items)]
        years = _YEARS.search(sentence)
        if years:
            items.insert(0, {"requirement": f"{years.group(1)}+ years of experience",
                             "min_years": int(years.group(1))})
        degree = _DEGREE.search(sentence)
        if degree:
            items.append({"requirement": degree.group(0) + " qualification"})
        for item in items:
            key = item["requirement"].lower()
            if key not in seen:
                seen.add(key)
                target.append({**item, "label": "", "context": sentence[:160]})
    return mandatory, preferred


def other_evidence(item: Any, name: str, resume: Dict[str, Any]) -> Optional[str]:
    """Evidence a skill list cannot give: years worked, a degree, or the phrase itself in the resume."""
    min_years = item.get("min_years") if isinstance(item, dict) else None
    total = resume.get("total_experience_years")
    if min_years and total is not None and not find_terms(name):
        if total >= min_years:
            return f"Present: {total} years across dated jobs (asked {min_years}+). The field is not verified."
        return None
    degree = _DEGREE.search(name)
    if degree:
        held = " ".join(str(e.get("degree", "")) for e in resume.get("education") or [] if isinstance(e, dict))
        asked = degree.group(0).lower()
        if "mba" in asked:
            ok = re.search(r"\bmba\b", held, re.IGNORECASE)
        else:
            ok = re.search(r"\b(b\.?\s?tech|b\.?\s?e\.?|b\.?\s?sc|b\.?\s?com|bachelor|master|mba|m\.?\s?tech)",
                           held, re.IGNORECASE)
        return f"Present: {held.strip()[:80]} (subject not verified)." if ok else None
    if len(name.split()) <= 3:
        for line in resume.get("evidence_lines") or []:
            if not NEGATED_LINE.search(line) and skill_in_text(name, line):
                return f"Present: resume says \"{line.strip()[:100]}\"."
    return None


def cite(name: str, resume: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The first resume line that states the requirement, preferring work lines over a skills list."""
    lines = resume.get("evidence_lines") or []
    wanted = find_terms(name) or ([name] if len(name.split()) <= 4 else [])
    hits = [(i, line) for i, line in enumerate(lines, 1) if not NEGATED_LINE.search(line)
            and any(t in find_terms(line) or skill_in_text(t, line) for t in wanted)]
    if not hits:
        return None
    number, line = next((h for h in hits if h[1].lstrip().startswith(("-", "*", "\u2022"))), hits[0])
    return {"line": number, "text": line.strip()[:160]}


def partly(name: str, resume: Dict[str, Any]) -> List[str]:
    """For a requirement naming several skills: the ones the resume does show."""
    terms = find_terms(name)
    if len(terms) < 2:
        return []
    held = set(find_terms("\n".join(resume.get("evidence_lines") or [])))
    return [t for t in terms if t in held]
