"""
utils/content_score.py
Weighted, rule-based score of what a resume says. No LLM; the same text always scores the same.

The eight categories and their weights are the ones Hirenix ships to the browser, which a real
scan showed to be its aggregation (docs/ATS_REVERSE_ENGINEERING_REPORT.md, section 14.3). The
checks and thresholds inside each category are InterviewIQ's own.

This is not an ATS score. It is shown on its own and never enters the fit composite or the
technical match. Parse readability is a separate score (utils/parse_readability.py).
"""

import re
from typing import Any, Dict, List, Optional

from utils.bullet_review import DUTY, METRIC, STRONG_VERBS, extract_bullets
from utils.heuristic_extractors import (clean_lines, extract_contact, extract_education,
                                        split_sections, strip_bullet)
from utils.keyword_coverage import _terms_in_requirement, _vocabulary, analyze_keyword_coverage, load_synonym_map

CATEGORY_WEIGHTS = {"contact": 5, "formatting": 10, "summary": 10, "keywords": 20,
                    "experience": 20, "impact_metrics": 20, "skills": 10, "education": 5}
CATEGORY_LABELS = {"contact": "Contact", "formatting": "Sections and length", "summary": "Summary",
                   "keywords": "Keywords from the job description", "experience": "Experience wording",
                   "impact_metrics": "Measurable results", "skills": "Skills", "education": "Education"}
BAND_STRONG = 80
BAND_FAIR = 60

# Thresholds. Each has a test on both sides of its boundary.
SUMMARY_CHARS = (80, 400)
BULLET_CHARS = (60, 180)
SKILL_COUNT = (8, 25)
WORD_COUNT = (150, 1000)
STRONG_VERB_SHARE = 0.6
QUANTIFIED_SHARE = 0.5
SKILL_DENSITY = 0.4
BULLET_LENGTH_SHARE = 0.6
KEYWORD_PASS_PCT = 75

BUZZWORDS = re.compile(
    r"\b(?:team player|hard[- ]?working|go[- ]getter|synergy|detail[- ]oriented|self[- ]motivated|"
    r"results?[- ]driven|passionate|dynamic individual|think outside the box|self[- ]starter)\b",
    re.IGNORECASE)
LOCATION = re.compile(r"^(?:(?:location|address)\s*:\s*)?[A-Z][A-Za-z .'\-]{1,30},\s*[A-Z][A-Za-z .]{1,30}$")
LOCATION_LABEL = re.compile(r"\b(?:location|address)\s*:", re.IGNORECASE)
DEV_ROLE = re.compile(r"\b(?:developer|software engineer|programmer|full[- ]?stack|back[- ]?end|"
                      r"front[- ]?end|data engineer|devops)\b", re.IGNORECASE)
SKILL_SPLIT = re.compile(r"[,;|•·]|\s{2,}")


def _check(label: str, ratio: float, detail: str, fix: str) -> Dict[str, Any]:
    ratio = max(0.0, min(1.0, ratio))
    return {"label": label, "ratio": round(ratio, 3), "status": "pass" if ratio >= 1 else "warn",
            "detail": detail, "fix": "" if ratio >= 1 else fix}


def _yes(ok: bool, label: str, found: str, missing: str, fix: str) -> Dict[str, Any]:
    return _check(label, 1.0 if ok else 0.0, found if ok else missing, fix)


def listed_skills(skill_lines: List[str]) -> List[str]:
    """Individual skills from the Skills section, with category labels ('Tools:') removed."""
    skills: List[str] = []
    seen = set()
    for line in skill_lines:
        body = strip_bullet(line)
        if ":" in body:
            body = body.split(":", 1)[1]
        for part in SKILL_SPLIT.split(body):
            skill = part.strip(" .()")
            if skill and len(skill) <= 40 and len(skill.split()) <= 4 and skill.lower() not in seen:
                seen.add(skill.lower())
                skills.append(skill)
    return skills


def _used_in(skill: str, text: str) -> bool:
    return re.search(r"(?<![A-Za-z0-9])" + re.escape(skill) + r"(?![A-Za-z0-9+#])", text, re.IGNORECASE) is not None


def _contact(lines: List[str], text: str, jd_text: str) -> List[Dict[str, Any]]:
    contact = extract_contact(text)
    header = [part.strip() for line in lines[:6] for part in re.split(r"\s*[|•·]\s*", line)]
    located = any(LOCATION.match(part) for part in header) or bool(LOCATION_LABEL.search(text))
    checks = [
        _yes(bool(contact["email"]), "Email", "Email address found.", "No email address.", "Add your email."),
        _yes(bool(contact["phone"]), "Phone", "Phone number found.", "No phone number.", "Add your phone number."),
        _yes("linkedin.com/" in text.lower(), "LinkedIn", "LinkedIn link found.", "No LinkedIn link.",
             "Add your linkedin.com/in/ address."),
        _yes(located, "Location", "Location found.", "No city and country near the top.",
             "Add your city and country, for example \"Pune, India\"."),
    ]
    if DEV_ROLE.search(jd_text or "\n".join(lines[:12])):
        checks.append(_yes("github.com/" in text.lower(), "GitHub", "GitHub link found.",
                           "No GitHub link, and this looks like a developer role.", "Add your GitHub address."))
    return checks


def _formatting(sections: Dict[str, List[str]], text: str) -> List[Dict[str, Any]]:
    missing = [name for name in ("experience", "education", "skills") if not sections.get(name)]
    words = len(text.split())
    low, high = WORD_COUNT
    return [
        _check("Core sections", (3 - len(missing)) / 3,
               "Experience, Education and Skills are present." if not missing
               else "Missing or empty: " + ", ".join(missing) + ".",
               "Add the missing sections under plain headings."),
        _yes(words >= low, "Enough content", f"{words} words.", f"Only {words} words; the resume is very thin.",
             f"Aim for at least {low} words."),
        _yes(words <= high, "Not too long", f"{words} words.", f"{words} words is long.",
             f"Cut to under {high} words."),
    ]


def _summary(sections: Dict[str, List[str]]) -> List[Dict[str, Any]]:
    summary = " ".join(sections.get("summary") or [])
    low, high = SUMMARY_CHARS
    if not summary:
        return [_check("Summary", 0, "No summary or profile section.",
                       f"Add a {low} to {high} character summary of what you do.")]
    found = sorted({m.lower() for m in BUZZWORDS.findall(summary)})
    return [
        _yes(low <= len(summary) <= high, "Summary length", f"{len(summary)} characters.",
             f"{len(summary)} characters, outside {low} to {high}.", f"Keep it between {low} and {high} characters."),
        _yes(not found, "Plain wording", "No stock phrases.", "Stock phrases: " + ", ".join(found) + ".",
             "Replace them with something you did."),
    ]


def _keywords(text: str, jd_text: str) -> List[Dict[str, Any]]:
    if not (jd_text or "").strip():
        return []
    pct = (analyze_keyword_coverage(text, jd_text).get("summary") or {}).get("keyword_coverage_pct")
    if pct is None:
        return []
    return [_check("Job description keywords", pct / KEYWORD_PASS_PCT, f"{pct}% of the job's keywords appear.",
                   "Where it is true, name the missing skills in your bullets. See Keyword Coverage.")]


def _experience(bullets: List[str]) -> List[Dict[str, Any]]:
    total = len(bullets)
    if not total:
        return [_check("Experience bullets", 0, "No experience bullets found.",
                       "Describe each role in bullet points under an Experience heading.")]
    strong = sum(1 for b in bullets
                 if (m := re.match(r"[A-Za-z']+", b)) and (m.group(0).lower() in STRONG_VERBS))
    duty = sum(1 for b in bullets if DUTY.search(b))
    low, high = BULLET_CHARS
    sized = sum(1 for b in bullets if low <= len(b) <= high)
    return [
        _check("Strong opening verbs", strong / total / STRONG_VERB_SHARE,
               f"{strong} of {total} bullets open with a strong action verb.",
               "Start bullets with what you did: Built, Reduced, Led."),
        _check("No duty phrases", (total - duty) / total,
               f"{duty} of {total} bullets say \"responsible for\" or similar." if duty else "No duty phrases.",
               "Replace the duty with the result you produced."),
        _check("Bullet length", sized / total / BULLET_LENGTH_SHARE,
               f"{sized} of {total} bullets are {low} to {high} characters.",
               f"Give short bullets context and split long ones; aim for {low} to {high} characters."),
    ]


def _impact(bullets: List[str]) -> List[Dict[str, Any]]:
    total = len(bullets)
    if not total:
        return [_check("Quantified results", 0, "No experience bullets to measure.",
                       "Add bullets that state what changed and by how much.")]
    quantified = sum(1 for b in bullets if METRIC.search(b))
    return [_check("Quantified results", quantified / total / QUANTIFIED_SHARE,
                   f"{quantified} of {total} bullets include a number.",
                   "Add figures you can defend: how much, how many, how fast.")]


def _skills(sections: Dict[str, List[str]]) -> List[Dict[str, Any]]:
    skills = listed_skills(sections.get("skills") or [])
    if not skills:
        return [_check("Skills list", 0, "No listed skills.", "Add a Skills section.")]
    used_text = "\n".join((sections.get("experience") or []) + (sections.get("projects") or []))
    used = [s for s in skills if _used_in(s, used_text)]
    if len(used) < len(skills):  # synonyms: "PowerBI" in a bullet supports "Power BI" in the list
        mapping = load_synonym_map()
        vocab = _vocabulary(mapping)
        shown = {c for _, c in _terms_in_requirement(used_text, vocab, mapping)}
        used += [s for s in skills if s not in used
                 and any(c in shown for _, c in _terms_in_requirement(s, vocab, mapping))]
    low, high = SKILL_COUNT
    return [
        _yes(low <= len(skills) <= high, "Number of skills", f"{len(skills)} skills listed.",
             f"{len(skills)} skills listed, outside {low} to {high}.", f"List {low} to {high} relevant skills."),
        _check("Skills shown in use", len(used) / len(skills) / SKILL_DENSITY,
               f"{len(used)} of {len(skills)} listed skills also appear in experience or projects.",
               "Show your listed skills at work in your bullets."),
    ]


def _education(lines: List[str], sections: Dict[str, List[str]]) -> List[Dict[str, Any]]:
    entries = extract_education(lines, sections)
    if not entries:
        return [_check("Education", 0, "No degree or school found.", "Add your degree, institution and year.")]
    first = entries[0]
    present = [part for part in ("degree", "institution", "year") if first.get(part)]
    absent = [part for part in ("degree", "institution", "year") if part not in present]
    return [_check("Education details", len(present) / 3,
                   "Degree, institution and year found." if not absent else "Missing: " + ", ".join(absent) + ".",
                   "Give the degree, institution and year together.")]


def score_content(resume_text: str, jd_text: str = "") -> Dict[str, Any]:
    """
    Category percentages, a weighted total, every check with its numbers, and the three changes
    worth the most points. Without a job description the keyword category is left out and the
    other weights are scaled up, which the result states.
    """
    if not (resume_text or "").strip():
        return {"success": False, "error": "resume_text is required."}
    lines = clean_lines(resume_text)
    sections = split_sections(lines)
    text = "\n".join(lines)
    bullets = extract_bullets(resume_text)

    checks = {
        "contact": _contact(lines, text, jd_text),
        "formatting": _formatting(sections, text),
        "summary": _summary(sections),
        "keywords": _keywords(resume_text, jd_text),
        "experience": _experience(bullets),
        "impact_metrics": _impact(bullets),
        "skills": _skills(sections),
        "education": _education(lines, sections),
    }

    categories = []
    weight_total = weighted = 0.0
    losses = []
    for key, weight in CATEGORY_WEIGHTS.items():
        rows = checks[key]
        pct = None
        if rows:
            share = sum(r["ratio"] for r in rows) / len(rows)
            pct = round(share * 100)
            weight_total += weight
            weighted += weight * share
            for r in rows:
                lost = weight * (1 - r["ratio"]) / len(rows)
                if lost > 0:
                    losses.append((lost, key, r))
        categories.append({"id": key, "label": CATEGORY_LABELS[key], "weight": weight, "score": pct, "checks": rows})

    total = int(weighted / weight_total * 100 + 0.5)  # weight_total is never 0: most categories always score
    losses.sort(key=lambda item: -item[0])
    improvements = [{"category": CATEGORY_LABELS[key], "label": r["label"], "detail": r["detail"], "fix": r["fix"],
                     "points": round(lost / weight_total * 100, 1)} for lost, key, r in losses[:3]]
    skipped: Optional[str] = None
    if not checks["keywords"]:
        skipped = "Keywords were not scored (no job description with Mandatory or Preferred requirements)."
    return {
        "success": True,
        "score": total,
        "band": "strong" if total >= BAND_STRONG else ("fair" if total >= BAND_FAIR else "needs_work"),
        "categories": categories,
        "top_improvements": improvements,
        "skipped": skipped,
        "note": ("InterviewIQ's own content rules. This is not an ATS score, and it does not change the fit "
                 "composite or the technical match."),
    }
