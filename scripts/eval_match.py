"""Scores the offline matching engine on the labelled cases in tests/fixtures/match_cases.json.

Run: PYTHONPATH=. python scripts/eval_match.py
The cases are synthetic and few: they show causes and regressions, not real-world accuracy.
Cases ending in _heldout are not used to build word lists.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import tests._isolation  # noqa: F401,E402

from agents.fit_analyzer import FitAnalyzerAgent  # noqa: E402
from agents.jd_analyzer import JDAnalyzerAgent  # noqa: E402
from agents.resume_reviewer import ResumeReviewerAgent  # noqa: E402


def evaluate(case):
    resume = ResumeReviewerAgent.__new__(ResumeReviewerAgent)._generate_failsafe_resume(case["resume"])
    jd = JDAnalyzerAgent.__new__(JDAnalyzerAgent)._generate_failsafe_jd(case["jd"])
    fit = FitAnalyzerAgent.__new__(FitAnalyzerAgent)._generate_failsafe_fit(resume, jd)
    got = " | ".join(resume["technical_skills"]).lower()
    rows = [r for r in fit["requirements_matrix"] if r["category"] == "Mandatory"]
    met = [int(r["status"] == "Matched") for r in rows]
    years = resume.get("total_experience_years") or 0
    result = {
        "skills": (sum(s.lower() in got for s in case["skills"]), len(case["skills"])),
        "jobs": int(len(resume["work_experience"]) == case["jobs"]),
        "years": int(abs(years - case["years"]) <= 0.6),
        "requirements": len(rows),
        "verdicts": None,
        "match_pct": fit["technical_match_pct"],
    }
    if case["met"] is not None:
        right = sum(a == b for a, b in zip(met, case["met"])) if len(met) == len(case["met"]) else 0
        result["verdicts"] = (right, len(case["met"]))
    return result


def main():
    with open(os.path.join(ROOT, "tests", "fixtures", "match_cases.json"), encoding="utf-8") as fh:
        cases = json.load(fh)
    for name, case in cases.items():
        r = evaluate(case)
        print(f"{name:16} skills {r['skills'][0]}/{r['skills'][1]}  jobs {r['jobs']}  years {r['years']}  "
              f"reqs {r['requirements']}  verdicts {r['verdicts']}  match {r['match_pct']}%")


if __name__ == "__main__":
    main()
