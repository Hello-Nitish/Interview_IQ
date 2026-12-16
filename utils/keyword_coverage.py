"""
utils/keyword_coverage.py
Deterministic keyword coverage: which job-description requirements appear in a resume, and where.

This is an explainable report, not a score. It never feeds the composite or the technical match
(those stay as they are in agents/fit_analyzer.py). Matching rules:
  * tokens are lower-cased; a token is compared after light stemming ('manage' = 'management')
  * spellings from data/keyword_synonyms.json are replaced by their canonical form first
  * a requirement is 'found' when its core phrase appears as a contiguous token sequence inside one
    resume line; a phrase split across two lines does not match
  * stop words ('experience', 'with', 'strong', ...) are ignored when forming the core phrase
  * a requirement with no core words left is 'not_scored' and is excluded from the coverage percentage
  * a sentence-style requirement ('Hands-on proficiency with Docker, Kubernetes and AWS') whose whole
    phrase is not in the resume is checked term by term against utils/skill_terms.py:
    'found' (all terms), 'partial' (some), 'missing' (none). When the sentence says 'or'
    ('Go or Python'), one term is enough. A sentence with no recognised term is 'not_scored' with a
    note to review it by hand, rather than reported as missing.
  * coverage_pct counts units: one per short requirement, one per term of a sentence requirement
    (one for an 'or' requirement)
"""

import json
import os
import re
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from utils.heuristic_extractors import _closes_section, _heading_key, clean_lines, extract_jd_requirements
from utils.skill_terms import CASE_SENSITIVE, SKILL_TERMS

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYNONYM_PATH = os.path.join(PROJECT_ROOT, "data", "keyword_synonyms.json")

STOP_WORDS = frozenset({
    "a", "an", "and", "or", "the", "of", "in", "on", "to", "with", "for", "by", "as", "at", "from",
    "experience", "experienced", "knowledge", "understanding", "familiarity", "proficiency", "proficient",
    "skill", "skills", "ability", "abilities", "strong", "good", "excellent", "working", "hands", "hand",
    "using", "use", "including", "etc", "plus", "years", "year", "background", "exposure", "solid",
    "demonstrated", "preferred", "required", "must", "have", "has", "be", "is", "are", "or", "etc",
})
TOKEN = re.compile(r"[a-z0-9+#]+")
STEM_SUFFIXES = ("ement", "ment", "ing", "ed", "es", "s", "e")
MIN_STEM = 4
MAX_LOCATIONS = 5
SHORT_REQUIREMENT_TOKENS = 3   # up to this many core words, a requirement is matched as one phrase
OR_WORD = re.compile(r"\bor\b", re.IGNORECASE)


def _tokens(text: str) -> List[str]:
    # A lone "#" is a markdown marker, which the resume side has already had removed.
    return [t for t in TOKEN.findall((text or "").lower()) if any(c.isalnum() for c in t)]


def _stem(token: str) -> str:
    """Light suffix stripping. A stem must keep at least MIN_STEM characters."""
    for suffix in STEM_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= MIN_STEM:
            return token[: -len(suffix)]
    return token


@lru_cache(maxsize=1)
def load_synonym_map(path: str = SYNONYM_PATH) -> Dict[Tuple[str, ...], Tuple[str, ...]]:
    """Variant token sequence -> canonical token sequence. Both sides are stemmed."""
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    mapping: Dict[Tuple[str, ...], Tuple[str, ...]] = {}
    for group in data.get("groups", []):
        canonical = tuple(_stem(t) for t in _tokens(group.get("canonical", "")))
        if not canonical:
            continue
        for variant in group.get("variants", []):
            key = tuple(_stem(t) for t in _tokens(variant))
            if key and key != canonical:
                mapping[key] = canonical
    return mapping


STOP_STEMS = frozenset(STOP_WORDS) | frozenset(_stem(w) for w in STOP_WORDS)


def _canonical(tokens: List[str], mapping: Dict[Tuple[str, ...], Tuple[str, ...]]) -> Tuple[str, ...]:
    """
    Stems the tokens, replaces any synonym span (longest first) with its canonical form, then drops
    stop words and numbers from the result. Both resume lines and requirements go through this, so
    'Master of Business Administration' and 'MBA' compare equal.
    """
    stems = [_stem(t) for t in tokens]
    longest = max((len(k) for k in mapping), default=1)
    out: List[str] = []
    i = 0
    while i < len(stems):
        for span in range(min(longest, len(stems) - i), 0, -1):
            key = tuple(stems[i:i + span])
            if key in mapping:
                out.extend(mapping[key])
                i += span
                break
        else:
            out.append(stems[i])
            i += 1
    return tuple(t for t in out if t not in STOP_STEMS and not t.isdigit())


def _core_tokens(requirement: str) -> List[str]:
    return [t for t in _tokens(requirement) if t not in STOP_WORDS and not t.isdigit()]


def _contains(haystack: Tuple[str, ...], needle: Tuple[str, ...]) -> bool:
    n = len(needle)
    return n > 0 and any(haystack[i:i + n] == needle for i in range(len(haystack) - n + 1))


def _resume_lines_with_sections(lines: List[str]) -> List[Dict[str, Any]]:
    """Each cleaned line with the section it sits under (None when no recognised heading applies)."""
    out: List[Dict[str, Any]] = []
    current: Optional[str] = None
    for idx, line in enumerate(lines):
        key = _heading_key(line)
        if key is not None:
            current = key
            # A heading such as 'Internship' is still evidence of that word.
            out.append({"index": idx, "section": key, "text": line})
            continue
        if _closes_section(line):
            # Same rule as split_sections: multi-word caps lines and known headings close the section.
            # A single caps token such as 'SQL' is content and keeps its section. The line is still searched.
            current = None
        out.append({"index": idx, "section": current or "unlabelled", "text": line})
    return out


def _vocabulary(mapping: Dict[Tuple[str, ...], Tuple[str, ...]]) -> List[Tuple[str, Tuple[str, ...]]]:
    out = []
    for term in SKILL_TERMS:
        canon = _canonical(_tokens(term), mapping)
        if canon:
            out.append((term, canon))
    return out


def _term_in(term: str, canon: Tuple[str, ...], text_canon: Tuple[str, ...], raw_text: str) -> bool:
    pattern = CASE_SENSITIVE.get(term)
    if pattern:
        return re.search(pattern, raw_text or "") is not None
    return _contains(text_canon, canon)


def _terms_in_requirement(requirement: str, vocab, mapping) -> List[Tuple[str, Tuple[str, ...]]]:
    req_canon = _canonical(_tokens(requirement), mapping)
    found = [(t, c) for t, c in vocab if _term_in(t, c, req_canon, requirement)]
    # Keep the longer term when one sits inside another ('Spring' inside 'Spring Boot').
    kept = [(t, c) for t, c in found
            if not any(len(c2) > len(c) and _contains(c2, c) for _, c2 in found)]
    seen, unique = set(), []
    for t, c in kept:
        if c not in seen:
            seen.add(c)
            unique.append((t, c))
    return unique


def _locate(predicate, resume_lines: List[Dict[str, Any]], resume_canon: List[Tuple[str, ...]]) -> List[Dict[str, Any]]:
    locations = []
    for entry, canon in zip(resume_lines, resume_canon):
        if predicate(entry, canon):
            locations.append({"section": entry["section"], "line": entry["index"] + 1, "excerpt": entry["text"][:160]})
            if len(locations) >= MAX_LOCATIONS:
                break
    return locations


def _score_group(items: List[Dict[str, str]], resume_lines: List[Dict[str, Any]],
                 mapping: Dict[Tuple[str, ...], Tuple[str, ...]], resume_canon: List[Tuple[str, ...]]) -> Dict[str, Any]:
    vocab = _vocabulary(mapping)
    rows: List[Dict[str, Any]] = []
    units_total = units_found = 0
    for item in items:
        requirement = item["requirement"]
        shown = item.get("label") or requirement  # keeps '3+ years of' for the reader; matching uses requirement
        source = item.get("context", "")
        needle = _canonical(_core_tokens(requirement), mapping)
        if not needle:
            rows.append({"keyword": shown, "status": "not_scored", "locations": [], "source": source})
            continue

        phrase_locations = _locate(lambda e, c: _contains(c, needle), resume_lines, resume_canon)
        terms = [] if phrase_locations else _terms_in_requirement(requirement, vocab, mapping)
        if phrase_locations or (not terms and len(needle) <= SHORT_REQUIREMENT_TOKENS):
            # The whole phrase is in the resume, or a short requirement names no known skill term.
            units_total += 1
            units_found += 1 if phrase_locations else 0
            rows.append({"keyword": shown, "status": "found" if phrase_locations else "missing",
                         "locations": phrase_locations, "source": source})
            continue
        if not terms:
            rows.append({"keyword": shown, "status": "not_scored", "locations": [], "source": source,
                         "note": "No specific skill term to check. Review this requirement by hand."})
            continue

        term_rows = []
        for term, canon in terms:
            locs = _locate(lambda e, c, t=term, k=canon: _term_in(t, k, c, e["text"]), resume_lines, resume_canon)
            term_rows.append({"term": term, "found": bool(locs), "locations": locs})
        hits = [t for t in term_rows if t["found"]]
        any_of = len(term_rows) > 1 and OR_WORD.search(requirement) is not None
        if any_of:
            status = "found" if hits else "missing"
            units_total += 1
            units_found += 1 if hits else 0
        else:
            status = "found" if len(hits) == len(term_rows) else ("partial" if hits else "missing")
            units_total += len(term_rows)
            units_found += len(hits)
        rows.append({
            "keyword": shown,
            "status": status,
            "match": "any" if any_of else "all",
            "terms": term_rows,
            "locations": [loc for t in hits for loc in t["locations"]][:MAX_LOCATIONS],
            "source": source,
        })

    return {
        "keywords": rows,
        "found": sum(1 for r in rows if r["status"] == "found"),
        "partial": sum(1 for r in rows if r["status"] == "partial"),
        "missing": sum(1 for r in rows if r["status"] == "missing"),
        "not_scored": sum(1 for r in rows if r["status"] == "not_scored"),
        "units_found": units_found,
        "units_total": units_total,
        "coverage_pct": round(units_found / units_total * 100, 1) if units_total else None,
    }


def analyze_keyword_coverage(resume_text: str, jd_text: str) -> Dict[str, Any]:
    """
    Reports which JD requirements appear in the resume and on which line and section.
    Requirements come from the JD's own Mandatory / Preferred labels (see extract_jd_requirements).
    """
    if not (resume_text or "").strip() or not (jd_text or "").strip():
        return {"success": False, "error": "Both resume_text and jd_text are required."}

    mapping = load_synonym_map()
    resume_lines = _resume_lines_with_sections(clean_lines(resume_text))
    resume_canon = [_canonical(_tokens(entry["text"]), mapping) for entry in resume_lines]

    mandatory, preferred = extract_jd_requirements(clean_lines(jd_text))
    mandatory_group = _score_group(mandatory, resume_lines, mapping, resume_canon)
    preferred_group = _score_group(preferred, resume_lines, mapping, resume_canon)

    units_total = mandatory_group["units_total"] + preferred_group["units_total"]
    units_found = mandatory_group["units_found"] + preferred_group["units_found"]
    return {
        "success": True,
        "summary": {
            "scored": units_total,
            "found": units_found,
            "keyword_coverage_pct": round(units_found / units_total * 100, 1) if units_total else None,
            "note": ("Explainable keyword check: one point per short requirement and per named skill in a "
                     "longer one. It does not change the fit composite or the technical match."),
        },
        "mandatory": mandatory_group,
        "preferred": preferred_group,
    }
