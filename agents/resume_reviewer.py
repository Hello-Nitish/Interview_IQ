import re
from agents.base_agent import BaseAgent
from utils.model_guard import merge, redact, scrub_secrets
from utils.work_history import parse_jobs, total_years
from utils.skill_terms import find_terms
from utils.heuristic_extractors import (
    BULLET_PREFIX, clean_lines, extract_contact, extract_education, extract_name,
    extract_listed_skills, extract_skills, split_sections, strip_bullet,
)

SKILL_LABEL_LINE = re.compile(
    r"^\s*(?:technical\s+|core\s+|key\s+)?(?:skills|tools|technologies|languages|frameworks)\s*[:\-]",
    re.IGNORECASE)

COMMON_SKILL_CATALOG = [
    "Python", "SQL", "Excel", "Financial Modeling", "Data Analysis", "Machine Learning", "Power BI",
    "Tableau", "AWS", "Azure", "GCP", "Git", "Docker", "Kubernetes", "Java", "C++", "C#", "Go",
    "JavaScript", "TypeScript", "React", "R", "Statistics", "Spark", "Hadoop", "Airflow", "dbt",
    "Snowflake", "Looker", "SAP", "Salesforce", "JIRA", "Agile", "Scrum", "Product Management",
    "Stakeholder Management", "Business Analysis", "Digital Transformation", "Power Query", "DAX",
    "NLP", "Deep Learning", "TensorFlow", "PyTorch", "Pandas", "NumPy", "Linux", "Problem Solving",
]

class ResumeReviewerAgent(BaseAgent):
    def __init__(self, api_key: str = None):
        system_instruction = (
            "You are an expert executive tech recruiter and interview screener. "
            "Your objective is to read the candidate resume, convert it into structured intelligence, "
            "and critically evaluate the candidate claims. Highlight items that an interviewer will challenge "
            "(e.g., specific model choices, metrics, individual vs team contributions, architectural decisions). "
            "Output strictly valid JSON conforming to the requested schema."
        )
        super().__init__(name="ResumeReviewer", role="Resume Intelligence and Challenge Detector", system_instruction=system_instruction, api_key=api_key)

    def review_resume(self, resume_text: str) -> dict:
        local = self._generate_failsafe_resume(resume_text)
        sent = redact(resume_text, local["candidate_name"])
        prompt = f'''
Analyze the following resume text carefully and extract structured insights.

RESUME TEXT:
{sent}

Return a JSON object with this exact structure:
{{
  "candidate_name": "Full name or Candidate",
  "contact_info": {{"email": "", "phone": "", "linkedin": "", "github": ""}},
  "summary": "Brief 2-3 sentence overview of candidate profile",
  "education": [
    {{"degree": "", "institution": "", "year": "", "grade_or_gpa": ""}}
  ],
  "technical_skills": ["skill1", "skill2"],
  "soft_skills": ["skill1", "skill2"],
  "projects": [
    {{
      "title": "",
      "technologies": ["tech1", "tech2"],
      "description": "",
      "interview_challenge_points": [
        "Probing question 1 (e.g., Why this architecture?)",
        "Probing question 2 (e.g., How did you validate data?)"
      ]
    }}
  ],
  "work_experience": [
    {{
      "role": "",
      "company": "",
      "duration": "",
      "achievements": [],
      "challenge_areas": ["Claim or metric that interviewer might drill down into"]
    }}
  ],
  "certifications": [],
  "achievements": [],
  "overall_interview_risk_areas": [
    "Key area where candidate appears vulnerable or over-claiming"
  ]
}}
'''
        try:
            result = self.run_json(prompt)
            if not isinstance(result, dict):
                raise ValueError("The model did not return a profile.")
            return merge(result, local, resume_text)
        except Exception as e:
            return self._generate_failsafe_resume(resume_text, error_reason=scrub_secrets(str(e)))

    def _generate_failsafe_resume(self, resume_text: str = "", error_reason: str = "") -> dict:
        """
        Offline failsafe profile extractor. It reports only what is literally present in the
        resume. Anything it cannot find is left empty, never invented, because this output is
        shown to candidates when no API quota is available.
        """
        text = (resume_text or "").replace("﻿", "")
        lines = clean_lines(text)
        sections = split_sections(lines)

        candidate_name = extract_name(lines) or "Candidate"
        contact = extract_contact(text)
        # Catalog matches plus the skills the candidate literally lists (no duplicates, order kept).
        skills = []
        seen_skills = set()
        inline_skill_lines = [line for line in lines if SKILL_LABEL_LINE.match(line)]
        listed = extract_listed_skills(sections.get("skills", []) + inline_skill_lines)
        for skill in extract_skills(text, COMMON_SKILL_CATALOG) + find_terms(text) + listed:
            if skill.lower() not in seen_skills:
                seen_skills.add(skill.lower())
                skills.append(skill)
        education = extract_education(lines, sections)

        summary_lines = sections.get("summary", [])
        summary = " ".join(summary_lines[:3])[:400] if summary_lines else ""

        experience = parse_jobs(sections.get("experience", []))

        projects = []
        for line in sections.get("projects", []):
            if BULLET_PREFIX.match(line) and projects:
                projects[-1]["description"] = (projects[-1]["description"] + " " + strip_bullet(line)).strip()
                projects[-1]["technologies"] = extract_skills(projects[-1]["title"] + " " + projects[-1]["description"], COMMON_SKILL_CATALOG)
            else:
                title = strip_bullet(line)
                projects.append({"title": title, "technologies": extract_skills(title, COMMON_SKILL_CATALOG),
                                 "description": "", "interview_challenge_points": []})

        certifications = [strip_bullet(line) for line in sections.get("certifications", [])]
        achievements = [strip_bullet(line) for line in sections.get("achievements", [])]

        risk_areas = []
        for line in lines:
            # Anchored on a non-digit and bounded so a long digit run is scanned once, not per digit.
            if re.search(r"(?<![\d.])\d{1,12}(?:\.\d{1,6})?\s{0,3}(%|x|percent|million|k\b|lakh|crore)", line, re.IGNORECASE):
                risk_areas.append(f"Be ready to explain how this figure was measured: \"{strip_bullet(line)[:120]}\"")
            if len(risk_areas) >= 3:
                break
        if not risk_areas:
            risk_areas = ["No quantified achievements were detected; prepare concrete metrics for your key projects."]

        return {
            "candidate_name": candidate_name,
            "contact_info": contact,
            "summary": summary,
            "education": education,
            "technical_skills": skills,
            "soft_skills": [],
            "projects": projects,
            "work_experience": experience,
            "total_experience_years": total_years(experience),
            "evidence_lines": lines,
            "certifications": certifications,
            "achievements": achievements,
            "overall_interview_risk_areas": risk_areas,
            "is_failsafe": True,
            "failsafe_reason": error_reason or "Offline extraction: only details present in the resume are shown."
        }
