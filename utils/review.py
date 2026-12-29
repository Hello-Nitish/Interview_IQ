"""Recruiter review of a fit result: edited requirements, overridden verdicts, comparison, Word export.

Scores are computed here, never typed in: technical match is Met mandatory rows / mandatory rows.
"""
import io
from typing import Any, Dict, List

from agents.fit_analyzer import FitAnalyzerAgent

VERDICTS = ("Met", "Partly", "Check by hand", "Not shown")
MAX_REQUIREMENTS = 60


def clean_requirements(items: Any) -> List[Dict[str, Any]]:
    """Validates the edited list. Raises ValueError with a message fit to show the user."""
    if not isinstance(items, list) or not items or len(items) > MAX_REQUIREMENTS:
        raise ValueError(f"Give between 1 and {MAX_REQUIREMENTS} requirements.")
    out, seen = [], set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("requirement"), str):
            raise ValueError("Each requirement needs a text.")
        text = item["requirement"].strip()[:200]
        override = item.get("override") or ""
        if override not in ("",) + VERDICTS:
            raise ValueError("Unknown verdict.")
        weight = item.get("weight", 1)
        if isinstance(weight, bool) or not isinstance(weight, int) or not 1 <= weight <= 5:
            raise ValueError("Weight must be a whole number from 1 to 5.")
        if text and text.lower() not in seen:
            seen.add(text.lower())
            out.append({"requirement": text, "must": item.get("must") is not False, "override": override,
                        "weight": weight})
    if not out:
        raise ValueError("Give at least one requirement.")
    return out


def review(profile: Dict[str, Any], items: List[Dict[str, Any]], role: str = "", company: str = "") -> Dict[str, Any]:
    def entry(item):
        years = item["requirement"].split("+")[0].strip()
        base = {"requirement": item["requirement"]}
        if "year" in item["requirement"].lower() and years.isdigit():
            base["min_years"] = int(years)
        return base

    jd = {"role_title": role, "company_name": company,
          "mandatory_skills": [entry(i) for i in items if i["must"]],
          "preferred_skills": [entry(i) for i in items if not i["must"]]}
    fit = FitAnalyzerAgent.__new__(FitAnalyzerAgent)._generate_failsafe_fit(profile, jd)
    wanted = {i["requirement"]: i["override"] for i in items}
    weights = {i["requirement"]: i["weight"] for i in items}
    for row in fit["requirements_matrix"]:
        override = wanted.get(row["requirement"])
        if override:
            row["system_verdict"], row["verdict"], row["override"] = row["verdict"], override, override
            row["status"] = "Matched" if override == "Met" else (
                "Missing" if row["category"] == "Mandatory" else "Missing (Pref)")
    for row in fit["requirements_matrix"]:
        row["weight"] = weights.get(row["requirement"], 1)
    must = [r for r in fit["requirements_matrix"] if r["category"] == "Mandatory"]
    met = sum(r["status"] == "Matched" for r in must)
    total = sum(r["weight"] for r in must)
    # With every weight at 1 this is the usual matched-over-total; heavier requirements count for more.
    pct = round(100 * sum(r["weight"] for r in must if r["status"] == "Matched") / total, 1) if total else 0.0
    fit.update(technical_match_pct=pct, placement_readiness_score=pct, reviewed=True,
               summary=f"{met} of {len(must)} must-have requirements met ({pct}% weighted technical match), after review.")
    return fit


def compare(states: List[Dict[str, Any]]) -> Dict[str, Any]:
    """A grid of verdicts per candidate. Candidates keep the order given: nobody is ranked."""
    candidates, rows = [], {}
    for index, state in enumerate(states):
        profile = state.get("profile") or {}
        candidates.append({"name": profile.get("candidate_name") or "Candidate",
                           "years": profile.get("total_experience_years"),
                           "role": (state.get("jd_analysis") or {}).get("role_title") or ""})
        for row in (state.get("fit_report") or {}).get("requirements_matrix") or []:
            name = str(row.get("requirement") or "")
            cells = rows.setdefault(name.lower(), {"requirement": name, "cells": {}})["cells"]
            cells[index] = row.get("verdict") or ("Met" if row.get("status") == "Matched" else "Not shown")
    return {"candidates": candidates,
            "rows": [{"requirement": r["requirement"],
                      "verdicts": [r["cells"].get(i, "Not asked") for i in range(len(states))]} for r in rows.values()]}


def resume_docx(profile: Dict[str, Any]) -> bytes:
    """A single-column Word resume (the layout applicant systems read reliably) from what was read."""
    from docx import Document

    def text(value: Any) -> str:
        return "".join(c for c in str(value or "") if c in "\t\n" or ord(c) >= 32)

    doc = Document()
    doc.add_heading(text(profile.get("candidate_name") or "Candidate"), 0)
    contact = profile.get("contact_info") or {}
    doc.add_paragraph(" | ".join(text(v) for v in contact.values() if v))
    if profile.get("summary"):
        doc.add_heading("Summary", 1)
        doc.add_paragraph(text(profile["summary"]))
    if profile.get("work_experience"):
        doc.add_heading("Experience", 1)
        for job in profile["work_experience"]:
            doc.add_heading(text(" | ".join(p for p in (job.get("role"), job.get("company"), job.get("duration")) if p)), 2)
            for bullet in job.get("achievements") or []:
                doc.add_paragraph(text(bullet), style="List Bullet")
    if profile.get("technical_skills"):
        doc.add_heading("Skills", 1)
        doc.add_paragraph(text(", ".join(profile["technical_skills"])))
    if profile.get("education"):
        doc.add_heading("Education", 1)
        for edu in profile["education"]:
            doc.add_paragraph(text(", ".join(p for p in (edu.get("degree"), edu.get("institution"), edu.get("year")) if p)))
    for key, title in (("projects", "Projects"), ("certifications", "Certifications")):
        if profile.get(key):
            doc.add_heading(title, 1)
            for item in profile[key]:
                value = " - ".join(p for p in (item.get("title"), item.get("description")) if p) if isinstance(item, dict) else item
                doc.add_paragraph(text(value), style="List Bullet")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
