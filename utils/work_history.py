"""Turns an experience section into jobs: title, company, dates, bullets and total years.

A job is anchored on a date range. Its title and company are on that line or in the plain lines
just above it. Without any date range, each plain line followed by bullets starts an entry.
"""
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_DATE = (r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*[’']?\s*(?:19|20)\d{2}"
         r"|(?:0?[1-9]|1[0-2])/(?:19|20)\d{2}|(?:19|20)\d{2})")
DATE_RANGE = re.compile(
    rf"\(?\s*\b({_DATE})\s*(?:-|–|—|to|till|until)\s*({_DATE}|present|current|now|date|till date)\b\s*\)?",
    re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[-*•·>▪●]+|\d+[.)])\s+")
_TITLE_WORDS = re.compile(
    r"\b(engineer|developer|analyst|manager|executive|associate|consultant|specialist|designer|intern|lead|"
    r"director|officer|nurse|teacher|partner|architect|scientist|accountant|assistant|coordinator|head|trainee)\b",
    re.IGNORECASE)
_SPLIT = re.compile(r"\s*(?:\||,|\s@\s|\sat\s|\s[-–—]\s)\s*")


def _month_index(text: str, is_end: bool) -> Optional[int]:
    """Months since year 0. A bare year counts from January to January, so '2019 - 2024' is 5 years."""
    text = text.strip().lower()
    if text in ("present", "current", "now", "date", "till date"):
        today = date.today()
        return today.year * 12 + today.month - 1
    year = re.search(r"(?:19|20)\d{2}", text)
    if not year:
        return None
    numeric = re.match(r"(\d{1,2})/", text)
    if numeric:
        month = int(numeric.group(1)) - 1
    elif text[:3] in _MONTHS:
        month = _MONTHS.index(text[:3])
    else:
        return int(year.group(0)) * 12
    return int(year.group(0)) * 12 + month + (1 if is_end else 0)


def date_span(line: str) -> Optional[Tuple[int, int, str]]:
    match = DATE_RANGE.search(line)
    if not match:
        return None
    start, end = _month_index(match.group(1), False), _month_index(match.group(2), True)
    if start is None or end is None or end < start:
        return None
    return start, end, match.group(0).strip(" ()")


def _title_company(parts: List[str]) -> Tuple[str, str]:
    if not parts:
        return "", ""
    titled = next((p for p in parts if _TITLE_WORDS.search(p)), parts[0])
    company = next((p for p in parts if p != titled), "")
    return titled, company


def parse_jobs(lines: List[str]) -> List[Dict[str, Any]]:
    lines = [line.replace("**", "").replace("__", "") for line in lines]  # markdown emphasis
    plain = [i for i, line in enumerate(lines) if not _BULLET.match(line)]
    dated = [i for i in plain if date_span(lines[i])]
    headers: List[Tuple[List[int], Optional[Tuple[int, int, str]]]] = []
    used: set = set()

    if dated:
        for i in dated:
            span = date_span(lines[i])
            own = DATE_RANGE.sub("", lines[i]).strip(" |,-–—()")
            block = [i]
            # 'Title | Company | dates' needs nothing more; otherwise look up to two lines above.
            if len([p for p in _SPLIT.split(own) if p]) < 2:
                j = i - 1
                while j >= 0 and len(block) < (3 if not own else 2) and j not in used \
                        and not _BULLET.match(lines[j]) and not date_span(lines[j]) and len(lines[j]) <= 90:
                    block.insert(0, j)
                    j -= 1
            used.update(block)
            headers.append((block, span))
    else:
        for i in plain:
            headers.append(([i], None))
            used.add(i)

    jobs = []
    for n, (block, span) in enumerate(headers):
        parts: List[str] = []
        for i in block:
            text = DATE_RANGE.sub("", lines[i]).strip(" |,-–—()")
            parts += [p.strip() for p in _SPLIT.split(text) if p.strip()]
        role, company = _title_company(parts)
        stop = headers[n + 1][0][0] if n + 1 < len(headers) else len(lines)
        bullets = [_BULLET.sub("", lines[i]).strip() for i in range(block[-1] + 1, stop) if i not in used]
        jobs.append({
            "role": role, "company": company, "duration": span[2] if span else "",
            "months": (span[1] - span[0]) if span else 0,
            "start_month": span[0] if span else None, "end_month": span[1] if span else None,
            "achievements": bullets, "challenge_areas": [],
        })
    return jobs


def total_years(jobs: List[Dict[str, Any]]) -> Optional[float]:
    """Years across all dated jobs; overlapping months are counted once. None without dates."""
    spans = sorted((j["start_month"], j["end_month"]) for j in jobs if j.get("start_month") is not None)
    if not spans:
        return None
    total, start, end = 0, spans[0][0], spans[0][1]
    for s, e in spans[1:]:
        if s > end:
            total, start, end = total + end - start, s, e
        else:
            end = max(end, e)
    return round((total + end - start) / 12, 1)
