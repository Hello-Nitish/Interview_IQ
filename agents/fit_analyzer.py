import json
import math
from agents.base_agent import BaseAgent
from utils.model_guard import for_model, person_in
from utils import semantic
from utils.requirements_extra import cite, other_evidence, partly
from utils.heuristic_extractors import DEGREE_PATTERN, extract_years_of_experience, requirement_matches

class FitAnalyzerAgent(BaseAgent):
    def __init__(self, api_key: str = None):
        system_instruction = (
            "You are a strategic career advisor and placement fit consultant. "
            "Compare the candidate structured resume against the structured job description. "
            "Do NOT just calculate a blunt keyword percentage. Determine the strategic INTERVIEW IMPLICATIONS "
            "of every match, weakness, and gap. Output strictly valid JSON."
        )
        super().__init__(name="FitAnalyzer", role="Resume-JD Strategic Gap and Placement Fit Engine", system_instruction=system_instruction, api_key=api_key)

    def analyze_fit(self, resume_profile: dict, jd_profile: dict) -> dict:
        prompt = f'''
Perform a strategic placement fit analysis between the candidate profile and the target job description.

CANDIDATE RESUME PROFILE:
{json.dumps(for_model(resume_profile, person_in(resume_profile)), indent=2)}

TARGET JOB DESCRIPTION PROFILE:
{json.dumps(jd_profile, indent=2)}

Return a JSON object with this exact structure:
{{
  "placement_readiness_score": 75,
  "summary": "2-3 sentence executive summary of overall candidate viability for this specific role",
  "candidate_details": {{
    "name": "Candidate Name from Resume",
    "candidate_id": "Candidate ID or Ref Code",
    "stage": "Early Stage / Student Fresher | Mid-Career",
    "current_program": "Current Degree / Program (e.g., PGDM/MBA 2025–2027)",
    "undergraduate": "Undergraduate Degree & CGPA (e.g., B.Tech / B.Com CGPA 8.8/10)",
    "schooling": "Schooling / Pre-University marks",
    "languages": "Languages spoken & fluency level"
  }},
  "experience_scoring": {{
    "points": 4,
    "max_points": 10,
    "evaluated_experience_summary": "Evaluated: Tenure and depth in relevant domain vs role benchmarks",
    "tier_matrix": [
      {{"range": ">= 8 Years", "points": "10 pts", "current": false}},
      {{"range": ">= 5 Years", "points": "8 pts", "current": false}},
      {{"range": ">= 3 Years", "points": "6 pts", "current": false}},
      {{"range": "< 3 Years", "points": "4 pts", "current": true}}
    ]
  }},
  "technical_rating": {{
    "mandatory_matched_count": 2,
    "total_mandatory_count": 7,
    "strict_match_percentage": 28.57,
    "deficit_severity": "Critical Skill Deficit | Manageable Gap | Strong Alignment",
    "formula_explanation": "Score = (Matched Skills / Total Mandatory Skills) * 100",
    "technical_rating_summary": "Overview of mandatory core capabilities matched vs critical skill gaps"
  }},
  "requirements_matrix": [
    {{
      "requirement": "Job Requirement Name from JD",
      "requirement_subtitle": "Key sub-competencies or contextual tools",
      "category": "Mandatory | Preferred",
      "evidence_or_gap": "Prefixed with 'Present:' or 'Missing:' or 'Not Pursued:' with concrete resume citation",
      "status": "Matched | Missing | Missing (Pref)"
    }}
  ],
  "communication_profile": {{
    "strengths": "Observable articulation and expressive strengths from resume leadership/profile",
    "technical_communication_gap": "Observations on technical terminology, metric precision, or executive brevity",
    "preliminary_rating": {{
      "interpersonal_score": 7.5,
      "technical_score": 4.0
    }},
    "prescreen_interview_questions": [
      {{
        "probe_title": "1. Stakeholder Synthesis",
        "question": "Concise high-level synthesis question testing communication under pressure"
      }},
      {{
        "probe_title": "2. Methodological Rigor",
        "question": "Deep-dive into resume methodology or project metrics"
      }},
      {{
        "probe_title": "3. Cross-Functional Coordination",
        "question": "Situational conflict/stakeholder alignment question"
      }}
    ]
  }},
  "problem_solving": {{
    "highlighted_project_name": "Name of prominent project from resume",
    "project_critique": "Critique of project methodology through an analytical and downside-risk lens",
    "technical_probes": [
      {{
        "probe_title": "Domain Stress-Testing Probe",
        "probe_question": "Challenging scenario question testing limits of project claims"
      }},
      {{
        "probe_title": "Execution / Modeling Probe",
        "probe_question": "Deep-dive question on technical execution mechanics or data modeling"
      }}
    ]
  }},
  "cultural_fit": {{
    "tenacity_discipline": "Observations on long-term commitment, arts, sports, or academic rigor",
    "growth_alignment": "Observations on team cohesion, leadership roles, and fast-paced adaptability",
    "service_continuity_factor": "Observations on hiring timeline, program completion dates, or corporate availability"
  }},
  "strong_matches": [
    {{
      "skill_or_area": "e.g. Python and SQL",
      "evidence_in_resume": "Used in project X and Y",
      "interview_implication": "High likelihood of in-depth technical problem solving or coding test"
    }}
  ],
  "partial_matches": [
    {{
      "skill_or_area": "e.g. Financial Modelling",
      "status": "Has basic knowledge but lacks required advanced tool",
      "interview_implication": "Will be tested on foundational concepts; should explain quick adaptability"
    }}
  ],
  "critical_gaps": [
    {{
      "skill_or_area": "e.g. Power BI",
      "jd_importance": "High",
      "strategic_advice": "Be honest about lack of formal exposure and highlight analogous tool knowledge"
    }}
  ],
  "top_5_interview_focus_areas": [
    "Specific topic 1 that candidate MUST prep immediately",
    "Specific topic 2",
    "Specific topic 3",
    "Specific topic 4",
    "Specific topic 5"
  ]
}}
'''
        try:
            res = self.run_json(prompt)
            if isinstance(res, dict):
                if "technical_match_pct" not in res:
                    res["technical_match_pct"] = res.get("technical_rating", {}).get("strict_match_percentage", 0.0)
                # The UI reads this figure directly, so a model's 150 or "nan" must not reach it.
                try:
                    pct = float(str(res["technical_match_pct"]).strip().rstrip("%"))
                except ValueError:
                    pct = math.nan
                res["technical_match_pct"] = min(100.0, max(0.0, pct)) if math.isfinite(pct) else None
            return res
        except Exception as e:
            return self._generate_failsafe_fit(resume_profile, jd_profile, error_reason=str(e))

    def _generate_failsafe_fit(self, resume_profile: dict = None, jd_profile: dict = None, error_reason: str = "") -> dict:
        """
        Offline fit analysis. Every status comes from literal evidence: a requirement is 'Matched'
        only when a resume skill or profile term appears in it as a whole token phrase. Facts that
        cannot be verified offline (communication, culture, programme details) are reported as
        'Not assessed offline' rather than invented.
        """
        resume_profile = resume_profile or {}
        jd_profile = jd_profile or {}

        candidate_name = resume_profile.get("candidate_name") or "Candidate"
        role_title = jd_profile.get("role_title") or "Target Role"
        company_name = jd_profile.get("company_name") or "Target Enterprise"

        evidence_terms = [str(s).strip() for s in (resume_profile.get("technical_skills") or []) if str(s).strip()]
        for project in resume_profile.get("projects") or []:
            if isinstance(project, dict):
                evidence_terms.extend(str(t) for t in (project.get("technologies") or []))
        for edu in resume_profile.get("education") or []:
            if isinstance(edu, dict):
                degree_match = DEGREE_PATTERN.search(str(edu.get("degree") or ""))
                if degree_match:
                    evidence_terms.append(degree_match.group(0))

        def name_of(item) -> str:
            if isinstance(item, dict):
                return str(item.get("requirement") or item.get("skill") or item.get("name") or item.get("title") or "").strip()
            return str(item or "").strip()

        req_matrix = []
        for category, items, miss_status in (
            ("Mandatory", jd_profile.get("mandatory_skills") or [], "Missing"),
            ("Preferred", jd_profile.get("preferred_skills") or [], "Missing (Pref)"),
        ):
            for item in items:
                req_name = name_of(item)
                if not req_name:
                    continue
                context = item.get("context", "") if isinstance(item, dict) else ""
                matched = requirement_matches(req_name, evidence_terms)
                # A years requirement is decided by the dated jobs, not by a shared word.
                if isinstance(item, dict) and item.get("min_years") and resume_profile.get("total_experience_years") is not None \
                        and resume_profile["total_experience_years"] < item["min_years"]:
                    matched = False
                found = None if matched else other_evidence(item, req_name, resume_profile)
                if found:
                    matched, evidence = True, found
                elif matched:
                    evidence = f"Present: resume lists a matching skill or project tool for {req_name}."
                elif partly(req_name, resume_profile):
                    evidence = f"Partly: the resume shows {', '.join(partly(req_name, resume_profile))} only."
                elif category == "Mandatory":
                    evidence = f"Missing: no matching skill, tool or project found in the resume for {req_name}."
                else:
                    evidence = f"Not evidenced: {req_name} is not mentioned in the resume."
                quote = cite(req_name, resume_profile) if matched else None
                if quote:
                    evidence = f"Present: line {quote['line']}: \"{quote['text']}\""
                verdict = "Met" if matched else "Partly" if partly(req_name, resume_profile) else "Not shown"
                if verdict == "Not shown":
                    near = semantic.suggest(req_name, resume_profile.get("evidence_lines") or [])
                    if near:
                        verdict = "Check by hand"
                        evidence = f"Check: line {near[0]} may show this: \"{near[1]}\""
                req_matrix.append({
                    "evidence_line": quote["line"] if quote else None,
                    "verdict": verdict,
                    "requirement": req_name,
                    "requirement_subtitle": context or ("Core requirement" if category == "Mandatory" else "Preferred requirement"),
                    "category": category,
                    "evidence_or_gap": evidence,
                    "status": "Matched" if matched else miss_status,
                })

        failsafe_reason = error_reason or "Offline analysis: statuses use exact resume evidence only."
        if not req_matrix:
            failsafe_reason = "Offline analysis: the job description did not yield parsable requirements, so no matrix is shown."

        mandatory_items = [r for r in req_matrix if r["category"] == "Mandatory"]
        matched_mandatory = [r for r in mandatory_items if r["status"] == "Matched"]
        total_mandatory = len(mandatory_items)
        match_pct = round((len(matched_mandatory) / total_mandatory) * 100, 1) if total_mandatory else 0.0
        # No floor or cap: without a model, readiness is the evidence match and nothing more.
        readiness_score = match_pct

        years = extract_years_of_experience(" ".join(
            [str(resume_profile.get("summary") or "")] +
            [str(e.get("role", "")) for e in (resume_profile.get("work_experience") or []) if isinstance(e, dict)]
        ))
        if years is None:
            points, tier_note = 4, "Experience duration not stated in resume; scored at the entry tier."
        elif years >= 8:
            points, tier_note = 10, f"About {years} years of experience stated."
        elif years >= 5:
            points, tier_note = 8, f"About {years} years of experience stated."
        elif years >= 3:
            points, tier_note = 6, f"About {years} years of experience stated."
        else:
            points, tier_note = 4, f"About {years} year(s) of experience stated."

        strong_matches = [{
            "skill_or_area": r["requirement"],
            "evidence_in_resume": r["evidence_or_gap"],
            "interview_implication": "Expect a deep-dive on how this was applied in practice.",
        } for r in req_matrix if r["status"] == "Matched"]

        critical_gaps = [{
            "skill_or_area": r["requirement"],
            "jd_importance": "High",
            "strategic_advice": f"Prepare a truthful, specific example of adjacent experience for {r['requirement']}, or address the gap directly.",
        } for r in req_matrix if r["status"] == "Missing"]

        top_focus = [g["skill_or_area"] for g in critical_gaps[:5]]
        if not top_focus:
            top_focus = [s["skill_or_area"] for s in strong_matches[:3]] or ["Walk through your strongest project end to end"]

        projects = [p for p in (resume_profile.get("projects") or []) if isinstance(p, dict)]
        first_project_name = str(projects[0].get("title") or "Not stated in resume") if projects else "Not stated in resume"

        education = resume_profile.get("education") or []
        education_line = "; ".join(
            " — ".join(part for part in (e.get("degree", ""), e.get("institution", "")) if part)
            for e in education if isinstance(e, dict)
        ) or "Not stated in resume"

        summary = (
            f"{candidate_name} is evaluated for {role_title} at {company_name}. "
            f"{len(matched_mandatory)} of {total_mandatory} mandatory requirements show resume evidence "
            f"({match_pct}% technical match)."
        ) if total_mandatory else (
            f"{candidate_name} is evaluated for {role_title} at {company_name}. "
            "No mandatory requirements could be parsed from the job description."
        )

        return {
            "technical_match_pct": match_pct,
            "placement_readiness_score": readiness_score,
            # L5: the offline readiness is a fixed formula, not an assessment; say so wherever it is shown.
            "placement_readiness_basis": "offline_estimate",
            "placement_readiness_note": "Offline estimate: equal to the technical match. It is not an AI review; add a Gemini key for a full assessment.",
            "summary": summary,
            "candidate_details": {
                "name": candidate_name,
                "candidate_id": "Not assigned (offline mode)",
                "stage": "Pre-placement",
                "current_program": education_line,
                "undergraduate": "See education section of resume",
                "schooling": "Not assessed offline",
                "languages": "Not assessed offline",
            },
            "experience_scoring": {
                "points": points,
                "max_points": 10,
                "evaluated_experience_summary": tier_note,
                "tier_matrix": [
                    {"range": ">= 8 Years", "points": "10 pts", "current": years is not None and years >= 8},
                    {"range": ">= 5 Years", "points": "8 pts", "current": years is not None and 5 <= years < 8},
                    {"range": ">= 3 Years", "points": "6 pts", "current": years is not None and 3 <= years < 5},
                    {"range": "< 3 Years", "points": "4 pts", "current": years is None or years < 3},
                ],
            },
            "technical_rating": {
                "mandatory_matched_count": len(matched_mandatory),
                "total_mandatory_count": total_mandatory,
                "strict_match_percentage": match_pct,
                "deficit_severity": "Manageable Gap" if match_pct >= 40.0 else "Critical Skill Deficit",
                "formula_explanation": "Score = (Matched Mandatory Skills / Total Mandatory Skills) * 100",
                "technical_rating_summary": f"Matched {len(matched_mandatory)} out of {total_mandatory} mandatory technical requirements.",
            },
            "requirements_matrix": req_matrix,
            "communication_profile": {
                "strengths": "Not assessed offline. Run the full analysis with an API key for communication feedback.",
                "technical_communication_gap": "Not assessed offline.",
                "preliminary_rating": {"interpersonal_score": None, "technical_score": None},
                "prescreen_interview_questions": [
                    {"probe_title": f"{i + 1}. Evidence check", "question": f"Walk me through the most important result behind '{g['skill_or_area']}'."}
                    for i, g in enumerate(critical_gaps[:3])
                ] or [{"probe_title": "1. Evidence check", "question": "Walk me through your most measurable project result."}],
            },
            "problem_solving": {
                "highlighted_project_name": first_project_name,
                "project_critique": "Not assessed offline.",
                "technical_probes": [],
            },
            "cultural_fit": {
                "tenacity_discipline": "Not assessed offline.",
                "growth_alignment": "Not assessed offline.",
                "service_continuity_factor": "Not assessed offline.",
            },
            "strong_matches": strong_matches,
            "partial_matches": [],
            "critical_gaps": critical_gaps,
            "top_5_interview_focus_areas": top_focus[:5],
            "is_failsafe": True,
            "failsafe_reason": failsafe_reason,
        }
