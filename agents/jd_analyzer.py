from agents.base_agent import BaseAgent
from utils.requirements_extra import prose_requirements
from utils.heuristic_extractors import clean_lines, extract_jd_company, extract_jd_requirements, extract_jd_role, extract_skills
from agents.resume_reviewer import COMMON_SKILL_CATALOG

class JDAnalyzerAgent(BaseAgent):
    def __init__(self, api_key: str = None):
        system_instruction = (
            "You are a talent acquisition specialist and corporate hiring manager. "
            "Your job is to dissect Job Descriptions (JDs) to extract true hiring requirements. "
            "Prioritize skills by how likely they will be vigorously tested in real-world interviews. "
            "Output strictly valid JSON."
        )
        super().__init__(name="JDAnalyzer", role="Job Description Dissector and Priority Mapper", system_instruction=system_instruction, api_key=api_key)

    def analyze_jd(self, jd_text: str) -> dict:
        prompt = f'''
Dissect the following Job Description (JD) into structured technical and organizational requirements.

JOB DESCRIPTION:
{jd_text}

Return a JSON object with this exact structure:
{{
  "role_title": "Target role title",
  "company_name": "Company name or Not Specified",
  "experience_level": "Entry / Mid / Senior",
  "mandatory_skills": [
    {{"requirement": "Mandatory capability name", "context": "How it is used on the desk"}}
  ],
  "preferred_skills": [
    {{"requirement": "Preferred qualification or tool", "context": "Why it is value-add"}}
  ],
  "required_technical_skills": [
    {{"skill": "Skill name", "priority": "High | Medium | Low", "context": "Usage context in role"}}
  ],
  "required_tools_and_platforms": ["Tool 1", "Tool 2"],
  "domain_knowledge": ["Domain 1", "Domain 2"],
  "soft_skills": ["Communication", "Problem Solving"],
  "top_interview_priority_areas": [
    "Most heavily weighted concept/skill interviewer will focus on 1",
    "Most heavily weighted concept/skill interviewer will focus on 2",
    "Most heavily weighted concept/skill interviewer will focus on 3"
  ]
}}
'''
        try:
            return self.run_json(prompt)
        except Exception as e:
            return self._generate_failsafe_jd(jd_text, error_reason=str(e))

    def _generate_failsafe_jd(self, jd_text: str = "", error_reason: str = "") -> dict:
        """
        Offline JD extractor. Requirements, preferred skills and tools come only from the JD's own
        text. Fields the text does not state (domain knowledge, soft skills, interview priorities)
        are returned empty rather than filled with a generic list.
        """
        text = (jd_text or "").replace("\ufeff", "")
        lines = clean_lines(text)

        role_title = extract_jd_role(lines, default="Target Role")
        company_name = extract_jd_company(lines, default="Target Enterprise")
        mandatory, preferred = extract_jd_requirements(lines)
        if not mandatory:   # a description written in prose has no requirement list
            mandatory, extra = prose_requirements(text)
            preferred = preferred or extra
        tools = extract_skills(text, COMMON_SKILL_CATALOG)

        required_technical = (
            [{"skill": m["requirement"], "priority": "High", "context": m["context"]} for m in mandatory]
            + [{"skill": p["requirement"], "priority": "Medium", "context": p["context"]} for p in preferred]
        )

        if mandatory or preferred:
            reason = error_reason
        else:
            reason = "Offline analysis: no requirement or preferred-skills section could be parsed from the job description."

        return {
            "role_title": role_title,
            "company_name": company_name,
            "experience_level": "Not stated in job description",
            "mandatory_skills": mandatory,
            "preferred_skills": preferred,
            "required_technical_skills": required_technical,
            "required_tools_and_platforms": tools,
            "domain_knowledge": [],
            "soft_skills": [],
            "top_interview_priority_areas": [],
            "is_failsafe": True,
            "failsafe_reason": reason,
        }
