"""
utils/rubric_packs.py
Domain rubric packs (replacement for the LoRA/PEFT backlog item).

A pack is a reviewed JSON file in data/rubrics/: detection keywords, rubric dimensions, and interview
probes for one field. It is selected from the job description by keyword score, and added to the
analysis as a checklist. No model is trained. Packs are drafts until a practitioner reviews them
(`status` in each file says so); add a pack by adding a JSON file with the same fields.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

PACK_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "rubrics")
MIN_SCORE = 3            # distinct detection keywords that must appear before a pack is suggested
REQUIRED = ("id", "title", "status", "detect", "dimensions")
# Words that many unrelated jobs use. They count, but cannot select a pack on their own:
# 'GCP' is also Google's cloud, and HR or sales jobs mention contracts and compliance.
GENERIC = frozenset({"gcp", "protocol", "data management", "contract", "compliance", "regulatory",
                     "drafting", "audit", "risk management", "portfolio"})


def load_packs(directory: str = PACK_DIR) -> List[Dict[str, Any]]:
    packs = []
    if not os.path.isdir(directory):
        return packs
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".json"):
            continue
        with open(os.path.join(directory, name), encoding="utf-8") as fh:
            pack = json.load(fh)
        missing = [k for k in REQUIRED if k not in pack]
        if missing:
            raise ValueError(f"Rubric pack {name} is missing: {', '.join(missing)}")
        packs.append(pack)
    return packs


def _score(pack: Dict[str, Any], text: str) -> List[str]:
    low = text.lower()
    return [k for k in pack["detect"] if re.search(r"(?<![a-z0-9])" + re.escape(k.lower()) + r"(?![a-z0-9])", low)]


def detect_pack(jd_text: str, packs: Optional[List[Dict[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    """Best matching pack for the job description, or None when no pack matches clearly."""
    packs = packs if packs is not None else load_packs()
    best, best_hits = None, []
    for pack in packs:
        hits = _score(pack, jd_text or "")
        if len(hits) > len(best_hits):
            best, best_hits = pack, hits
    if best is None or len(best_hits) < MIN_SCORE or set(best_hits) <= GENERIC:
        return None
    return {
        "id": best["id"], "title": best["title"], "status": best["status"],
        "matched_keywords": best_hits, "dimensions": best["dimensions"],
        "note": best.get("note", ""),
    }
