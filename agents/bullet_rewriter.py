"""
agents/bullet_rewriter.py
Gemini rewrites for flagged resume bullets (Phase C). Every proposal still goes through
utils.bullet_review.guard_rewrite, which rejects anything not supported by the source bullet.
"""

import json
from typing import Any, Dict, List

from agents.base_agent import BaseAgent

SYSTEM = (
    "You edit resume bullets. You may reorder, tighten and change verbs, but you must not add any "
    "number, percentage, company, product, tool, technology or achievement that is not in the "
    "original bullet. If a measurable result is missing, do not invent one: write the bullet "
    "without it. Output strictly valid JSON."
)


class BulletRewriterAgent(BaseAgent):
    def __init__(self, api_key: str = None):
        super().__init__(name="BulletRewriter", role="Resume bullet editor", system_instruction=SYSTEM,
                         api_key=api_key)

    def __call__(self, flagged: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        prompt = (
            "Rewrite each bullet to fix the listed issues. Keep the index of the bullet you rewrite.\n"
            "Issues: no_metric (keep it honest: do not add a figure), weak_verb, duty_phrasing, passive, "
            "too_long, too_short.\n\n"
            f"Bullets:\n{json.dumps(flagged, ensure_ascii=False, indent=2)}\n\n"
            'Return: {"rewrites": [{"index": 0, "rewrite": "..."}]}'
        )
        result = self.run_json(prompt)
        rewrites = result.get("rewrites") if isinstance(result, dict) else result
        return rewrites if isinstance(rewrites, list) else []
