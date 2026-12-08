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
"""

import json
import os
import re
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from utils.heuristic_extractors import _closes_section, _heading_key, clean_lines, extract_jd_requirements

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


def _tokens(text: str) -> List[str]:
    return TOKEN.findall((text or "").lower())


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
            continue
        if _closes_section(line):
            # Same rule as split_sections: multi-word caps lines and known headings close the section.
            # A single caps token such as 'SQL' is content and keeps its section. The line is still searched.
            current = None
        out.append({"index": idx, "section": current or "unlabelled", "text": line})
    return out


def _score_group(items: List[Dict[str, str]], resume_lines: List[Dict[str, Any]],
                 mapping: Dict[Tuple[str, ...], Tuple[str, ...]], resume_canon: List[Tuple[str, ...]]) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    for item in items:
        requirement = item["requirement"]
        shown = item.get("label") or requirement  # keeps '3+ years of' for the reader; matching uses requirement
        needle = _canonical(_core_tokens(requirement), mapping)
        if not needle:
            rows.append({"keyword": shown, "status": "not_scored", "locations": [], "source": item.get("context", "")})
            continue
        locations = []
        for entry, canon in zip(resume_lines, resume_canon):
            if _contains(canon, needle):
                locations.append({
                    "section": entry["section"],
                    "line": entry["index"] + 1,
                    "excerpt": entry["text"][:160],
                })
                if len(locations) >= MAX_LOCATIONS:
                    break
        rows.append({
            "keyword": shown,
            "status": "found" if locations else "missing",
            "locations": locations,
            "source": item.get("context", ""),
        })
    scored = [r for r in rows if r["status"] != "not_scored"]
    found = sum(1 for r in scored if r["status"] == "found")
    pct = round(found / len(scored) * 100, 1) if scored else None
    return {
        "keywords": rows,
        "found": found,
        "missing": len(scored) - found,
        "not_scored": len(rows) - len(scored),
        "coverage_pct": pct,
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

    scored = (mandatory_group["found"] + mandatory_group["missing"]
              + preferred_group["found"] + preferred_group["missing"])
    found = mandatory_group["found"] + preferred_group["found"]
    return {
        "success": True,
        "summary": {
            "scored": scored,
            "found": found,
            "keyword_coverage_pct": round(found / scored * 100, 1) if scored else None,
            "note": "Explainable keyword check. It does not change the fit composite or the technical match.",
        },
        "mandatory": mandatory_group,
        "preferred": preferred_group,
    }
