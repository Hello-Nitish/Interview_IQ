"""
agents/content_coach.py
Optional Gemini wording for the content score's top improvements. The score and the findings are
rule-based; the model only phrases advice, and advice that introduces a figure or a skill found
in neither the resume, the job description nor the finding is dropped.
"""

import json
import re
from typing import Any, Callable, Dict, List

from agents.base_agent import BaseAgent
from utils.keyword_coverage import _terms_in_requirement, _vocabulary, load_synonym_map

SYSTEM = (
    "You coach a candidate on their resume. For each finding write at most two sentences of "
    "specific advice. Never tell them to claim a number, tool, skill or achievement they have not "
    "stated, and never invent one. Output strictly valid JSON."
)
NUMBER = re.compile(r"\d+(?:\.\d+)?")


class ContentCoachAgent(BaseAgent):
    def __init__(self, api_key: str = None):
        super().__init__(name="ContentCoach", role="Resume coach", system_instruction=SYSTEM, api_key=api_key)

    def __call__(self, findings: List[Dict[str, Any]], resume_text: str) -> List[Dict[str, Any]]:
        prompt = (
            f"Resume:\n{resume_text[:12000]}\n\n"
            f"Findings:\n{json.dumps(findings, ensure_ascii=False, indent=2)}\n\n"
            'Return: {"advice": [{"index": 0, "text": "..."}]}'
        )
        result = self.run_json(prompt)
        advice = result.get("advice") if isinstance(result, dict) else result
        return advice if isinstance(advice, list) else []


def add_advice(report: Dict[str, Any], coach: Callable, resume_text: str, jd_text: str = "") -> None:
    """Attaches guarded advice to the top improvements. A failing model changes nothing."""
    improvements = report.get("top_improvements") or []
    if not improvements:
        return
    findings = [{"index": i, "category": item["category"], "detail": item["detail"]}
                for i, item in enumerate(improvements)]
    try:
        proposals = coach(findings, resume_text) or []
    except Exception:
        return
    mapping = load_synonym_map()
    vocab = _vocabulary(mapping)

    def terms(value: str) -> set:
        found = set()
        for line in value.split("\n"):
            found |= {canon for _, canon in _terms_in_requirement(line, vocab, mapping)}
        return found

    source = f"{resume_text}\n{jd_text}"
    known_terms = terms(source)
    for proposal in proposals:
        index = proposal.get("index") if isinstance(proposal, dict) else None
        if not isinstance(index, int) or not 0 <= index < len(improvements):
            continue
        text = str(proposal.get("text") or "").strip()[:400]
        item = improvements[index]
        context = f"{source}\n{item['detail']}\n{item['fix']}"
        if not text or set(NUMBER.findall(text)) - set(NUMBER.findall(context)):
            continue
        if terms(text) - known_terms:
            continue
        item["advice"] = text
