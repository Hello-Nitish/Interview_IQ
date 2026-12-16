"""The model never sees contact details, and is believed only where the resume backs it up."""
import unittest
from unittest import mock

import tests._isolation  # noqa: F401
from agents.resume_reviewer import ResumeReviewerAgent
from utils.model_guard import redact

RESUME = """Maria Joseph
maria@example.com | +91 98765 43210 | linkedin.com/in/maria

Experience
Staff Nurse, City Care Hospital
June 2019 - May 2024
- Managed ICU patients on ventilators, ACLS certified
"""


def review(reply=None, error=None):
    agent = ResumeReviewerAgent.__new__(ResumeReviewerAgent)
    sent = []

    def run_json(prompt):
        sent.append(prompt)
        if error:
            raise error
        return reply

    with mock.patch.object(agent, "run_json", run_json, create=True):
        return agent.review_resume(RESUME), sent[0]


class ModelGuardTests(unittest.TestCase):
    def test_contact_details_are_not_sent(self):
        _, prompt = review({})
        for private in ("Maria", "Joseph", "maria@example.com", "98765", "linkedin.com/in"):
            self.assertNotIn(private, prompt)
        self.assertIn("2019 - May 2024", prompt)

    def test_only_stated_skills_are_kept_and_local_facts_win(self):
        out, _ = review({"technical_skills": ["ACLS", "ventilators", "Kubernetes"], "candidate_name": "Wrong"})
        self.assertIn("ACLS", out["technical_skills"])
        self.assertNotIn("Kubernetes", out["technical_skills"])
        self.assertEqual(out["unverified_skills_dropped"], 1)
        self.assertEqual(out["candidate_name"], "Maria Joseph")
        self.assertEqual(out["work_experience"][0]["company"], "City Care Hospital")

    def test_an_error_never_carries_the_key(self):
        out, _ = review(error=RuntimeError("bad request key=AIzaSyFAKEFAKEFAKEFAKEFAKE"))
        self.assertTrue(out["is_failsafe"])
        self.assertNotIn("AIza", out["failsafe_reason"])

    def test_year_ranges_are_not_phone_numbers(self):
        self.assertIn("2015-2019 2020-2024", redact("2015-2019 2020-2024"))


class LaterPromptTests(unittest.TestCase):
    def test_fit_and_question_prompts_carry_no_identity(self):
        from agents.fit_analyzer import FitAnalyzerAgent
        from agents.question_bank import QuestionBankAgent

        profile = ResumeReviewerAgent.__new__(ResumeReviewerAgent)._generate_failsafe_resume(RESUME)
        fit = {"candidate_details": {"name": "Maria Joseph"}, "summary": "Maria Joseph is strong."}
        for agent, call in ((FitAnalyzerAgent, lambda a: a.analyze_fit(profile, {})),
                            (QuestionBankAgent, lambda a: a.generate_questions(profile, {}, fit))):
            instance = agent.__new__(agent)
            sent = []
            with mock.patch.object(instance, "run_json", lambda p: sent.append(p) or {}, create=True):
                call(instance)
            for private in ("Maria", "maria@example.com", "98765"):
                self.assertNotIn(private, sent[0], agent.__name__)


if __name__ == "__main__":
    unittest.main()
