"""
utils/export_bundle.py
Standard export of saved sessions (Phase 29 replacement): one JSON document per session plus the
dossier PDF, in a zip. The same JSON is what the optional webhook sends.

Defaults protect the candidate: contact details are removed and the raw resume and job description
text is left out. Both can be switched on explicitly.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from utils.database import DatabaseManager

SCHEMA = "interviewiq.session.v1"
EXPORT_KEYS = ("candidate_name", "profile", "jd_analysis", "fit_report", "question_bank", "online_test",
               "test_results", "feedback", "curriculum_plan", "company_intel", "round_number", "created_at")
SOURCE_KEYS = ("resume_raw_text", "jd_raw_text")
CONTACT_KEYS = {"email", "emails", "phone", "phones", "linkedin", "github", "portfolio", "website",
                "address", "contact", "contact_info", "location_address"}
EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,255}\.[\w.-]{1,255}")
PHONE = re.compile(r"\+?\d[\d\s().-]{8,}\d")
PROFILE_URL = re.compile(r"(?:https?://)?(?:www\.)?(?:linkedin\.com/in|github\.com)/[\w%.\-/]+", re.I)
MAX_SESSIONS = 200


def _scrub_number(match) -> str:
    groups = re.findall(r"\d+", match.group(0))
    years = [g for g in groups if re.fullmatch(r"(?:19|20)\d\d", g)]
    dates = len(years) >= 2 and all(g in years or len(g) <= 2 for g in groups)  # "2015-2019 2020-2024"
    return "[phone removed]" if not dates and sum(map(len, groups)) >= 10 else match.group(0)


def _scrub_text(text: str) -> str:
    text = EMAIL.sub("[email removed]", text)
    text = PROFILE_URL.sub("[profile removed]", text)
    return PHONE.sub(_scrub_number, text)


def redact(value: Any) -> Any:
    """Removes contact fields by key name and scrubs emails and phone numbers from every string."""
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items() if str(k).lower() not in CONTACT_KEYS}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return _scrub_text(value)
    return value


def build_session_document(session_id: str, state: Dict[str, Any], redact_contact: bool = True,
                           include_source: bool = False) -> Dict[str, Any]:
    keys = EXPORT_KEYS + (SOURCE_KEYS if include_source else ())
    body = {k: state[k] for k in keys if k in state and state[k] not in (None, {}, [])}
    if not include_source:  # the profile keeps every resume line for evidence quotes
        profile = body.get("profile")
        if isinstance(profile, dict):
            body["profile"] = {k: v for k, v in profile.items() if k != "evidence_lines"}
        fit = body.get("fit_report")
        if isinstance(fit, dict) and isinstance(fit.get("requirements_matrix"), list):
            body["fit_report"] = {**fit, "requirements_matrix": [
                {**r, "evidence_or_gap": f"Present: line {r['evidence_line']} of the resume."} if r.get("evidence_line") else r
                for r in fit["requirements_matrix"] if isinstance(r, dict)]}
    if redact_contact:
        body = redact(body)
    return {
        "schema": SCHEMA,
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "session_id": session_id,
        "contact_removed": bool(redact_contact),
        "source_text_included": bool(include_source),
        "data": body,
    }


def _state_for_pdf(state: Dict[str, Any]) -> Dict[str, Any]:
    combined = dict(state)
    if "fit_report" in combined and "fit_data" not in combined:
        combined["fit_data"] = combined["fit_report"]
    if isinstance(combined.get("profile"), dict):
        combined["resume_data"] = combined["profile"]
        combined["candidate_name"] = (combined["profile"].get("candidate_name") or combined["profile"].get("name")
                                      or combined.get("candidate_name") or "Candidate")
    if "jd_analysis" in combined:
        combined["jd_data"] = combined["jd_analysis"]
    return combined


def build_bundle(session_ids: List[str], redact_contact: bool = True, include_source: bool = False,
                 include_pdf: bool = True) -> Tuple[bytes, Dict[str, Any]]:
    """Returns (zip bytes, report). Sessions that cannot be loaded are listed under 'skipped'."""
    from utils.pdf_exporter import PDFDossierExporter

    if len(session_ids) > MAX_SESSIONS:
        raise ValueError(f"At most {MAX_SESSIONS} sessions per export.")
    buf = io.BytesIO()
    included: List[str] = []
    skipped: List[Dict[str, str]] = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for sid in session_ids:
            state = DatabaseManager.load_session_state(sid) if isinstance(sid, str) else None
            if not state:
                skipped.append({"session_id": str(sid)[:80], "reason": "not found"})
                continue
            doc = build_session_document(sid, state, redact_contact, include_source)
            zf.writestr(f"{sid}.json", json.dumps(doc, indent=2, ensure_ascii=False))
            if include_pdf:
                pdf_state = _state_for_pdf(state)
                if redact_contact:
                    pdf_state = redact(pdf_state)
                try:
                    zf.writestr(f"{sid}.pdf", PDFDossierExporter.generate_dossier_pdf(pdf_state))
                except Exception as e:
                    skipped.append({"session_id": sid, "reason": f"pdf failed: {str(e)[:80]}"})
            included.append(sid)
        manifest = {"schema": SCHEMA, "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "sessions": included, "contact_removed": bool(redact_contact),
                    "source_text_included": bool(include_source)}
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    return buf.getvalue(), {"count": len(included), "skipped": skipped,
                            "contact_removed": bool(redact_contact), "source_text_included": bool(include_source)}
