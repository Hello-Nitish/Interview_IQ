"""Guards around the language model: what is sent to it, and what is believed from it.

Sent: the resume without name, email, phone or profile links (a postal address is not detected).
Believed: only skills the resume states word for word. Name, contact details and work history
come from the local parsers, not from the model.
"""
import re
from typing import Any, Dict, List

_EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,255}\.[\w.-]{1,255}")
_URL = re.compile(r"(?:https?://|www\.)\S+|(?:linkedin\.com|github\.com)/\S+", re.IGNORECASE)
_PHONE = re.compile(r"(?<![\w.])\+?\(?\d[\d ().-]{8,}\d(?![\w.])")
_KEY = re.compile(r"AIza[0-9A-Za-z_\-]{10,}")


def redact(text: str, name: str = "") -> str:
    def phone(match):
        digits = re.sub(r"\D", "", match.group(0))
        years = re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", match.group(0))
        return match.group(0) if len(digits) < 10 or len(years) >= 2 else "[PHONE]"

    text = _EMAIL.sub("[EMAIL]", text or "")
    text = _URL.sub("[LINK]", text)
    text = _PHONE.sub(phone, text)
    if name and name != "Candidate":
        for part in [name, *[p for p in name.split() if len(p) > 2]]:
            text = re.sub(r"(?<!\w)" + re.escape(part) + r"(?!\w)", "[CANDIDATE]", text, flags=re.IGNORECASE)
    return text


def scrub_secrets(message: str) -> str:
    return _KEY.sub("[KEY]", message or "")


def stated(phrase: str, text: str) -> bool:
    words = str(phrase).split()
    if not words:
        return False
    pattern = r"\s+".join(re.escape(w) for w in words)
    return re.search(r"(?<![\w+#])" + pattern + r"(?![\w+#])", text, re.IGNORECASE) is not None


def merge(model: Dict[str, Any], local: Dict[str, Any], text: str) -> Dict[str, Any]:
    """The model's reading, limited to what the resume shows, over the local reading."""
    def strings(value: Any) -> List[str]:
        return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []

    skills, seen = list(local["technical_skills"]), {s.lower() for s in local["technical_skills"]}
    dropped = 0
    for skill in strings(model.get("technical_skills")):
        if not stated(skill, text):
            dropped += 1
        elif skill.lower() not in seen:
            seen.add(skill.lower())
            skills.append(skill)

    result = dict(local)
    for key in ("summary", "soft_skills", "projects", "overall_interview_risk_areas"):
        if model.get(key):
            result[key] = model[key]
    for project in result.get("projects") or []:
        if isinstance(project, dict):
            project["technologies"] = [t for t in strings(project.get("technologies")) if stated(t, text)]
    result.update({"technical_skills": skills, "is_failsafe": False, "failsafe_reason": "",
                   "engine": "model", "unverified_skills_dropped": dropped})
    return result


_PRIVATE_KEYS = frozenset({"candidate_name", "name", "contact_info", "contact", "candidate_details",
                           "evidence_lines", "email", "phone", "linkedin", "github"})


def for_model(value: Any, person: str = "") -> Any:
    """A copy of a profile or report that is safe to put in a prompt."""
    if isinstance(value, dict):
        return {k: for_model(v, person) for k, v in value.items() if k not in _PRIVATE_KEYS}
    if isinstance(value, list):
        return [for_model(v, person) for v in value]
    return redact(value, person) if isinstance(value, str) else value


def person_in(*profiles: Any) -> str:
    for profile in profiles:
        if isinstance(profile, dict):
            found = profile.get("candidate_name") or (profile.get("candidate_details") or {}).get("name")
            if found and found != "Candidate":
                return str(found)
    return ""
