"""
utils/bullet_review.py
Phase C: bullet-level resume review.

1. Deterministic checks on each experience bullet (no LLM): measurable outcome, action verb,
   passive or duty phrasing, length.
2. Suggestions: offline templates that never invent numbers, names or tools.
3. Optional LLM rewrites, passed through an evidence guardrail: a rewrite is rejected when it adds
   a number, a capitalised name or a known skill term that is not in the source bullet. The
   rewrite must also cite its source bullet by index. This extends the offline honesty rule
   (evidence only) to LLM output.
4. Interview probes tied to the keyword-coverage gaps, not generic prompts.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

from utils.heuristic_extractors import clean_lines, split_sections, strip_bullet

METRIC = re.compile(r"\d|%|\$|₹|€|£|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|twice|double|half)\b",
                    re.IGNORECASE)
WEAK_OPENERS = {
    "responsible", "worked", "helped", "assisted", "involved", "participated", "handled", "tasked",
    "duties", "did", "made", "was", "were", "worked on", "in charge",
}
STRONG_VERBS = {
    "achieved", "architected", "automated", "built", "cut", "delivered", "designed", "developed",
    "drove", "engineered", "established", "grew", "improved", "increased", "launched", "led",
    "managed", "migrated", "negotiated", "optimised", "optimized", "owned", "reduced", "redesigned",
    "resolved", "saved", "scaled", "shipped", "spearheaded", "streamlined", "created", "implemented",
    "analysed", "analyzed", "coordinated", "mentored", "trained", "secured", "won", "accelerated",
    "consolidated", "defined", "deployed", "directed", "expanded", "generated", "introduced",
    "modernised", "modernized", "oversaw", "pioneered", "produced", "rebuilt", "refactored",
    "restructured", "transformed", "wrote",
}
PASSIVE = re.compile(r"\b(?:was|were|been|being|is|are)\s+(?:\w+ly\s+)?\w+(?:ed|en)\b", re.IGNORECASE)
DUTY = re.compile(r"\b(?:responsible for|in charge of|duties included|tasked with|involved in)\b", re.IGNORECASE)
ROLE_OR_DATE_LINE = re.compile(
    r"(?:\b(?:19|20)\d{2}\b.*(?:present|current|\b(?:19|20)\d{2}\b))|^\S.*\|\s*\S.*\b(?:19|20)\d{2}\b",
    re.IGNORECASE)
# A marked line is a role line only when it is short and ends in a date range or uses '|'.
MARKED_ROLE_LINE = re.compile(
    r"\||(?:19|20)\d{2}\s*(?:[-\u2013\u2014]|to)\s*(?:[A-Za-z]+\.?\s+)?(?:(?:19|20)\d{2}|present|current)\)?\s*$",
    re.IGNORECASE)
MAX_ROLE_WORDS = 10
MAX_WORDS = 35
MIN_WORDS = 5
MAX_BULLETS = 30

SUGGESTIONS = {
    "no_metric": "Add the measurable result: how much, how many, how fast, or for how many users. "
                 "Use only a figure you can stand behind in an interview.",
    "weak_verb": "Start with what you did, using a strong action verb (for example Built, Reduced, Led).",
    "duty_phrasing": "Describe the outcome you produced, not the duty you held.",
    "passive": "Use active voice so it is clear what you did yourself.",
    "too_long": "Split this into two bullets, or cut it to the action and the result.",
    "too_short": "Add the context: what you worked on, for whom, and the result.",
}


def _first_word(text: str) -> str:
    match = re.match(r"[A-Za-z']+", text)
    return match.group(0).lower() if match else ""


def extract_bullets(resume_text: str) -> List[str]:
    """Experience bullets: lines under the Experience heading that are not role or date lines."""
    lines = clean_lines(resume_text)
    experience = split_sections(lines).get("experience", [])
    bullets = []
    for line in experience:
        body = strip_bullet(line)
        words = body.split()
        is_bullet = body != line.strip()
        if not body:
            continue
        if ROLE_OR_DATE_LINE.search(body) and (
                not is_bullet or (len(words) <= MAX_ROLE_WORDS and MARKED_ROLE_LINE.search(body))):
            continue
        if not is_bullet and len(words) < 8:
            continue  # a short unmarked line is usually a role or company name
        bullets.append(body)
        if len(bullets) >= MAX_BULLETS:
            break
    return bullets


def check_bullet(text: str) -> List[Dict[str, str]]:
    """Deterministic findings for one bullet. Each finding has id, label and suggestion."""
    findings: List[Dict[str, str]] = []
    words = text.split()
    first = _first_word(text)
    first_two = " ".join(w.lower() for w in words[:2])

    if not METRIC.search(text):
        findings.append({"id": "no_metric", "label": "No measurable outcome"})
    if DUTY.search(text):
        findings.append({"id": "duty_phrasing", "label": "Describes a duty, not a result"})
    elif first in WEAK_OPENERS or first_two in WEAK_OPENERS:
        findings.append({"id": "weak_verb", "label": "Weak opening verb"})
    elif first not in STRONG_VERBS and not first.endswith("ed"):
        findings.append({"id": "weak_verb", "label": "Does not start with an action verb"})
    if PASSIVE.search(text) and not DUTY.search(text):
        findings.append({"id": "passive", "label": "Passive voice"})
    if len(words) > MAX_WORDS:
        findings.append({"id": "too_long", "label": f"Long ({len(words)} words)"})
    elif len(words) < MIN_WORDS:
        findings.append({"id": "too_short", "label": f"Very short ({len(words)} words)"})
    for f in findings:
        f["suggestion"] = SUGGESTIONS[f["id"]]
    return findings


# ---------- evidence guardrail ----------

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
NAME = re.compile(r"\b[A-Z][a-zA-Z0-9.+#-]*[A-Za-z0-9+#]\b|\b[A-Z]{2,}\b")


def _normal_numbers(text: str) -> set:
    return {n.replace(",", "") for n in NUMBER.findall(text or "")}


def guard_rewrite(source: str, rewrite: str) -> Optional[str]:
    """
    Returns None when the rewrite only uses facts from the source, else the reason it is rejected.
    New numbers, new capitalised names (companies, products, tools) and new known skill terms are
    treated as invented. The first word of a sentence is not counted as a name.
    """
    if not rewrite or not rewrite.strip():
        return "Empty rewrite."
    added_numbers = _normal_numbers(rewrite) - _normal_numbers(source)
    if added_numbers:
        return "Adds figures not in the original: " + ", ".join(sorted(added_numbers))

    sentence_starts = {m.group(1) for m in re.finditer(r"(?:^|[.!?]\s+)([A-Z][a-zA-Z]*)", rewrite)}

    def in_source(name: str) -> bool:
        """The name appears in the source as a whole word (case-insensitive), whatever surrounds it."""
        return re.search(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", source, re.IGNORECASE) is not None

    added_names = sorted({n.strip(".-") for n in NAME.findall(rewrite)
                          if n not in sentence_starts and not in_source(n.strip(".-"))})
    if added_names:
        return "Adds names not in the original: " + ", ".join(added_names)

    from utils.keyword_coverage import _terms_in_requirement, _vocabulary, load_synonym_map
    mapping = load_synonym_map()
    vocab = _vocabulary(mapping)
    src_terms = {t for t, _ in _terms_in_requirement(source, vocab, mapping)}
    new_terms = sorted({t for t, _ in _terms_in_requirement(rewrite, vocab, mapping)} - src_terms)
    if new_terms:
        return "Adds skills not in the original: " + ", ".join(new_terms)
    return None


Rewriter = Callable[[List[Dict[str, Any]]], List[Dict[str, Any]]]


def _apply_rewrites(rows: List[Dict[str, Any]], rewriter: Rewriter) -> str:
    """Asks the rewriter for rewrites of flagged bullets and keeps only those that pass the guard."""
    flagged = [{"index": r["index"], "text": r["text"], "issues": [f["id"] for f in r["findings"]]}
               for r in rows if r["findings"]]
    if not flagged:
        return "none_needed"
    proposals = rewriter(flagged) or []
    by_index = {r["index"]: r for r in rows}
    for p in proposals:
        idx = p.get("index") if isinstance(p, dict) else None
        row = by_index.get(idx)
        if row is None:
            continue  # a rewrite that does not cite a real source bullet is dropped
        rewrite = str(p.get("rewrite") or "").strip()
        reason = guard_rewrite(row["text"], rewrite)
        if reason:
            row["rewrite_rejected"] = reason
        else:
            row["rewrite"] = rewrite
    return "llm"


# ---------- probes ----------

def gap_probes(keyword_coverage: Optional[Dict[str, Any]], limit: int = 6) -> List[Dict[str, str]]:
    """Interview probes for missing or partly covered JD requirements, citing the JD line."""
    if not keyword_coverage or not keyword_coverage.get("success"):
        return []
    probes: List[Dict[str, str]] = []
    for group_name in ("mandatory", "preferred"):
        for row in (keyword_coverage.get(group_name) or {}).get("keywords", []):
            missing_terms = [t["term"] for t in row.get("terms", []) if not t.get("found")]
            if row.get("status") == "missing" and not missing_terms:
                topic = row["keyword"]
            elif row.get("status") in ("missing", "partial") and missing_terms:
                topic = ", ".join(missing_terms)
            else:
                continue
            probes.append({
                "requirement": row["keyword"],
                "group": group_name,
                "probe": (f"The role asks for {topic}, and your resume does not show it. "
                          f"Prepare a specific example of when you used {topic}, or of the closest "
                          "related work, and be ready to say plainly what you have not done yet."),
            })
            if len(probes) >= limit:
                return probes
    return probes


def review_bullets(resume_text: str, rewriter: Optional[Rewriter] = None,
                   keyword_coverage: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Full Phase C report. Without a rewriter, only deterministic checks and templates are used."""
    bullets = extract_bullets(resume_text)
    rows = [{"index": i, "text": b, "findings": check_bullet(b)} for i, b in enumerate(bullets)]
    rewrite_mode = "offline"
    rewrite_error = None
    if rewriter is not None and rows:
        try:
            rewrite_mode = _apply_rewrites(rows, rewriter)
        except Exception as e:  # the LLM is optional; never fail the review because of it
            rewrite_mode, rewrite_error = "offline", str(e)[:200]
    with_metric = sum(1 for r in rows if not any(f["id"] == "no_metric" for f in r["findings"]))
    return {
        "success": True,
        "bullets": rows,
        "summary": {
            "bullets": len(rows),
            "flagged": sum(1 for r in rows if r["findings"]),
            "with_measurable_outcome": with_metric,
        },
        "rewrite_mode": rewrite_mode,
        "rewrite_error": rewrite_error,
        "probes": gap_probes(keyword_coverage),
        "note": ("Checks are rule-based. Suggested rewrites use only facts already in each bullet; "
                 "any rewrite that adds a number, name or skill is rejected and not shown."),
    }
