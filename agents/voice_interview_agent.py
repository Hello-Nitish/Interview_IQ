from agents.base_agent import BaseAgent

class VoiceInterviewAgent(BaseAgent):
    """
    Voice interviewer: writes the opening question from the candidate's profile and the job.
    """

    def __init__(self, api_key: str = None):
        system_instruction = (
            "You are an executive hiring director and talent acquisition leader conducting a rigorous, "
            "competency-grounded job interview. "
            "You ask challenging, conversational scenario questions based on the candidate's resume and job description. "
            "When the candidate gives vague, high-level answers, you probe deeply for specifics, trade-offs, metrics, and STAR details. "
            "You evaluate both the substantive domain content and verbal executive presence. "
            "Output strictly valid JSON."
        )
        super().__init__(name="VoiceInterviewAgent", role="Adaptive Conversational Voice Interviewer", system_instruction=system_instruction, api_key=api_key)

    def start_interview(self, resume_profile: dict, jd_profile: dict, fit_profile: dict) -> dict:
        """Formulates the opening interview turn based on candidate bio and challenge areas."""
        cand_name = resume_profile.get("candidate_name", "Candidate")
        role_title = jd_profile.get("role_title", "Target Role")
        challenges = resume_profile.get("challenge_areas", [])
        top_challenge = "methodological depth"
        if challenges:
            first_c = challenges[0]
            if isinstance(first_c, dict):
                top_challenge = first_c.get("area") or first_c.get("challenge") or str(first_c)
            elif isinstance(first_c, str):
                top_challenge = first_c.strip() or "methodological depth"

        prompt = f"""
Candidate: {cand_name}
Target Role: {role_title}
Key Scrutiny Area: {top_challenge}

Generate an authentic, welcoming yet probing opening interview question.
Ask the candidate to introduce their background, highlight their core capability for {role_title},
and specifically address their experience with {top_challenge}.

Return strict JSON:
{{
  "turn_number": 1,
  "interviewer_question": "Welcoming greeting and initial scenario question...",
  "target_dimension": "Core Background & Strategic Fit",
  "expected_elements": ["STAR context", "Specific project metric", "Clear role alignment"]
}}
"""
        try:
            return self.run_json(prompt)
        except Exception:
            return {
                "turn_number": 1,
                "interviewer_question": f"Welcome {cand_name}. To begin our assessment for the {role_title} position, could you walk me through your academic and project background, and explain how your specific hands-on experiences prepare you to handle real-world operational challenges?",
                "target_dimension": "Core Background & Strategic Fit",
                "expected_elements": ["STAR context", "Specific project metric", "Clear role alignment"]
            }
