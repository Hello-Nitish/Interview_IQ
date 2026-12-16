"""
Regressions from the scoring and parsing audit. Each test failed before its fix.
"""

import os
import subprocess
import sys
import time
import unittest
from unittest import mock

import _isolation  # noqa: F401  (must come before application modules)

from agents.feedback_agent import FeedbackAgent
from agents.fit_analyzer import FitAnalyzerAgent
from agents.online_test_agent import OnlineTestAgent
from agents.voice_interview_agent import VoiceInterviewAgent
from utils import keyword_coverage
from utils.bullet_review import extract_bullets
from utils.curriculum_resources import CurriculumResourceLibrary
from utils.document_parser import DocumentParser
from utils.domain_vocabulary import DomainVocabularyCorrector
from utils.heuristic_extractors import (clean_lines, extract_education, extract_jd_requirements,
                                        extract_name, extract_skills, extract_years_of_experience,
                                        requirement_matches)
from utils.parse_readability import analyze_parse_readability

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# A fixed synonym map, so these tests do not depend on the shipped data file.
SYNONYMS = {("postgr",): ("postgresql",)}


def _requirements(jd: str):
    mandatory, preferred = extract_jd_requirements(clean_lines(jd))
    return [m["requirement"] for m in mandatory], [p["requirement"] for p in preferred]


@mock.patch.object(keyword_coverage, "load_synonym_map", lambda *a: SYNONYMS)
class TestTechnicalMatch(unittest.TestCase):
    def test_ordinary_words_are_not_skills(self):
        for requirement, skill in (("C-level stakeholder management", "C"), ("R&D project leadership", "R"),
                                   ("Go-to-market strategy", "Go"), ("Ability to excel under pressure", "Excel"),
                                   ("Net promoter score analysis", ".NET")):
            self.assertFalse(requirement_matches(requirement, [skill]), requirement)
        self.assertEqual(extract_skills("Owned go-to-market and the drive to excel", ["Go", "Excel"]), [])

    def test_real_uses_still_match(self):
        for requirement, skill in (("Programming in C", "C"), ("Go or Python", "Go"),
                                   ("Advanced Excel", "Excel"), ("proficient in excel", "Excel"),
                                   ("ASP.NET services", ".NET"), (".NET", ".NET")):
            self.assertTrue(requirement_matches(requirement, [skill]), requirement)

    def test_every_named_skill_is_needed_unless_alternatives(self):
        need_all = "Hands-on proficiency with Docker, Kubernetes and AWS"
        self.assertFalse(requirement_matches(need_all, ["Docker"]))
        self.assertTrue(requirement_matches(need_all, ["Docker", "Kubernetes", "AWS"]))
        self.assertTrue(requirement_matches("Docker or Kubernetes", ["Docker"]))
        self.assertTrue(requirement_matches("A cloud platform such as AWS, Azure or GCP", ["Azure"]))

    def test_synonyms_and_parenthesised_skills_count(self):
        self.assertTrue(requirement_matches("PostgreSQL", ["Postgres"]))
        self.assertTrue(requirement_matches("Experience with Lambda", ["AWS (EC2, S3, Lambda)"]))
        self.assertFalse(requirement_matches("Basic accounting", ["Python (basic)"]))


class TestFeedbackTopics(unittest.TestCase):
    def test_topics_match_on_whole_tokens(self):
        fit = {"requirements_matrix": [{"requirement": "C", "status": "Missing"},
                                       {"requirement": "Java", "status": "Missing"},
                                       {"requirement": "SQL", "status": "Matched"}]}
        tests = {"topic_breakdown": [
            {"topic": "Docker", "accuracy_percentage": 50.0, "is_weak": True},
            {"topic": "JavaScript", "accuracy_percentage": 50.0, "is_weak": True},
            {"topic": "NoSQL", "accuracy_percentage": 90.0, "is_weak": False}]}
        sources = {t["topic"]: t["source"]
                   for t in FeedbackAgent().build_unified_topic_readiness(fit, tests)}
        self.assertEqual(sources["Docker"], "Online Test")
        self.assertEqual(sources["JavaScript"], "Online Test")
        self.assertEqual(sources["NoSQL"], "Online Test")

    def test_fit_input_is_finite_and_within_range(self):
        self.assertEqual(FeedbackAgent._fit_input({"technical_match_pct": 150}), (100.0, False))
        self.assertEqual(FeedbackAgent._fit_input({"technical_match_pct": -20}), (0.0, False))
        for bad in ("nan", "inf", float("nan")):
            self.assertEqual(FeedbackAgent._fit_input({"technical_match_pct": bad}), (65.0, True))

    def test_model_fit_percentage_is_clamped(self):
        agent = FitAnalyzerAgent()
        with mock.patch.object(agent, "run_json",
                               return_value={"technical_rating": {"strict_match_percentage": 150}}):
            self.assertEqual(agent.analyze_fit({}, {})["technical_match_pct"], 100.0)


class TestJobDescriptionHeadings(unittest.TestCase):
    def test_common_requirement_headings(self):
        for heading in ("What you’ll need:", "What you'll need", "Technical Skills:",
                        "Skills Required:", "Basic Qualifications", "Must-haves:"):
            self.assertEqual(_requirements(f"{heading}\n- Python")[0], ["Python"], heading)

    def test_other_sections_are_not_requirements(self):
        self.assertEqual(_requirements("Requirements:\n- Python\nPerks:\n- Free lunch")[0], ["Python"])
        self.assertEqual(_requirements("Requirements:\n- Python\nWhat you'll do:\n- Standups")[0], ["Python"])
        self.assertEqual(_requirements("Responsibilities:\nRequirements gathering from stakeholders\n"
                                       "Mentor juniors"), ([], []))
        self.assertEqual(_requirements("Requirements\n- Python\nPlus, we offer free lunch")[1], [])

    def test_inline_labels_still_work(self):
        self.assertEqual(_requirements("Requirements: Python, SQL")[0], ["Python", "SQL"])
        self.assertEqual(_requirements("Must have strong Python")[0], ["strong Python"])
        self.assertEqual(_requirements("Nice to have: Kafka")[1], ["Kafka"])


class TestTranscriptCorrection(unittest.TestCase):
    def test_ordinary_speech_is_left_alone(self):
        for said in ("Let me see how we pass the data to the service", "I improved it a bit the next quarter",
                     "I play the piano", "Macy was my manager"):
            self.assertEqual(DomainVocabularyCorrector.correct_transcription(said)["corrected"], said)

    def test_terms_are_repaired_in_context(self):
        fixed = DomainVocabularyCorrector.correct_transcription("a macy framework for piano margins")
        self.assertEqual(fixed["corrected"], "a MECE framework for P&L margins")


class TestBulletsAndDocuments(unittest.TestCase):
    def test_bullets_that_mention_years_are_kept(self):
        bullets = ["Migrated 2000 users before the current release",
                   "Reduced costs in 2019 and again in 2021 by 30% across teams"]
        self.assertEqual(extract_bullets("Experience\n" + "\n".join("- " + b for b in bullets)), bullets)

    def test_marked_role_lines_are_still_skipped(self):
        self.assertEqual(extract_bullets("Experience\n- Engineer | Acme | 2019 - 2021\n"
                                         "- Analyst, Acme, 2017 - Present"), [])

    def test_long_runs_are_cleaned_quickly(self):
        for blob in (b"a" * 100000, b"a" + b" " * 100000 + b"b"):
            started = time.perf_counter()
            DocumentParser.extract_text_from_bytes(blob, "r.txt")
            self.assertLess(time.perf_counter() - started, 3.0)

    def test_hyphenated_line_wraps_are_still_joined(self):
        self.assertEqual(DocumentParser.extract_text_from_bytes(b"manage-\nment", "r.txt")["text"], "management")

    def test_windows_and_utf16_text_files(self):
        cp1252 = DocumentParser.extract_text_from_bytes(b"Led team\x92s work", "r.txt")["text"]
        self.assertEqual(cp1252, "Led team's work")
        utf16 = DocumentParser.extract_text_from_bytes("Priya Sharma".encode("utf-16"), "r.txt")["text"]
        self.assertEqual(utf16, "Priya Sharma")

    def test_accented_names_and_initials(self):
        for name in ("José García", "R Priya", "Zoë Müller"):
            report = analyze_parse_readability(f"{name}\npriya@example.com\n".encode("utf-8"), "r.txt")
            self.assertNotIn("name_not_found", [f["id"] for f in report["findings"]], name)
            self.assertEqual(extract_name([name]), name)


class TestResumeFacts(unittest.TestCase):
    def test_age_is_not_experience(self):
        self.assertIsNone(extract_years_of_experience("I am a 22 year old student"))
        self.assertIsNone(extract_years_of_experience("a 10-year-old codebase, 10 years old"))
        self.assertEqual(extract_years_of_experience("5 years of experience"), 5)

    def test_ordinary_words_are_not_degrees(self):
        for line in ("Eager to be part of a fast team", "Certified Scrum Master", "Willing to be relocated"):
            self.assertEqual(extract_education([line], {}), [], line)
        for line in ("B.E. Computer Science", "BE in Mechanical", "Master of Science"):
            self.assertEqual(len(extract_education([line], {})), 1, line)


class TestOfflineExamAndCurriculum(unittest.TestCase):
    def test_every_topic_is_examined_and_gaps_come_first(self):
        checklist = [{"topic": f"T{i}", "weight": 1.0} for i in range(25)] + [{"topic": "GAP", "weight": 2.5}]
        questions = OnlineTestAgent()._generate_failsafe_test(checklist, {"role_title": "Engineer"}, 30)["questions"]
        self.assertEqual(len({q["topic"] for q in questions}), 26)
        self.assertEqual(questions[0]["topic"], "GAP")

    def test_correct_option_written_with_its_text(self):
        agent = OnlineTestAgent()
        for written in ("A) Trace the record", "(a)", "A.", "Option A", "a"):
            score = agent.score_test([{"question_id": 1, "correct_option": written}], {"1": "A"})
            self.assertEqual(score["score"], 1, written)
        prose = agent.score_test([{"question_id": 1, "correct_option": "A full rewrite"}], {"1": "A"})
        self.assertEqual(prose["score"], 0)

    def test_star_schema_is_not_behavioural(self):
        topic = "Star schema data modeling"
        self.assertNotEqual(CurriculumResourceLibrary.normalize_topic_key(topic), "behavioral star")
        ids = [r["resource_id"] for r in CurriculumResourceLibrary.get_resources(topic)]
        self.assertFalse([i for i in ids if i.startswith("star_")])
        self.assertEqual(CurriculumResourceLibrary.normalize_topic_key("STAR method"), "behavioral star")


class TestDeadCodeAndConfiguration(unittest.TestCase):
    def test_unused_methods_are_gone(self):
        self.assertFalse(hasattr(DocumentParser, "_normalize_text"))
        self.assertFalse(hasattr(VoiceInterviewAgent, "process_turn"))

    def test_env_file_does_not_override_the_environment(self):
        # load_dotenv is replaced before the import, so no .env file is read.
        code = ("import dotenv; dotenv.load_dotenv = lambda *a, **k: print(k.get('override'));"
                "import utils.gemini_client")
        out = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True,
                             text=True, timeout=120)
        self.assertEqual(out.stdout.split()[:1], ["False"], out.stderr[-500:])


if __name__ == "__main__":
    unittest.main()


class CompanyNameTests(unittest.TestCase):
    def test_company_under_a_markdown_title_is_read(self):
        from utils.heuristic_extractors import extract_jd_company
        lines = ["# Senior Distributed Systems Engineer", "**GlobalTech Solutions — Bengaluru / Remote**",
                 "", "## Requirements", "- 3+ years experience"]
        self.assertEqual(extract_jd_company(lines, "Target Enterprise"), "GlobalTech Solutions")

    def test_a_job_title_before_a_dash_is_not_a_company(self):
        from utils.heuristic_extractors import extract_jd_company
        self.assertEqual(extract_jd_company(["Senior Engineer — Remote", "Build things"], "Target Enterprise"),
                         "Target Enterprise")
