"""
tests/test_content_score.py
Content score, recruiter checks and the flattened-skills-table check (2026-12-10), built from the
reverse-engineering report of public resume checkers.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import io
import unittest

from agents.content_coach import add_advice
from utils.content_score import (BULLET_CHARS, CATEGORY_WEIGHTS, SKILL_COUNT, SUMMARY_CHARS,
                                 listed_skills, score_content)
from utils.parse_readability import analyze_parse_readability
from utils.recruiter_checks import TOTAL_CHECKS, recruiter_flags

STRONG = """Priya Sharma
priya.sharma@example.com | +91 98765 43210 | Pune, India | linkedin.com/in/priyasharma

Summary
Product analyst with four years in e-commerce. I turn funnel data into roadmap decisions and ship with engineering.

Experience
Product Analyst, Acme Retail | 03/2021 - 02/2025
- Built a SQL funnel dashboard used by 40 product managers, cutting weekly reporting time by 6 hours.
- Led 12 A/B tests in Mixpanel that raised checkout conversion from 2.1% to 2.9% over two quarters.
- Automated the monthly revenue pack in Excel with Python, reducing errors from 14 to 1 per month.

Education
MBA in Marketing
Lahore University of Management Sciences, 2021

Skills
SQL, Python, Excel, Mixpanel, Tableau, Jira, Figma, A/B testing
""" + ("Worked closely with design and engineering partners on discovery research and delivery planning. " * 8)

WEAK = """Sam Roe

Experience
- Responsible for reports
- Helped the team

Skills
Excel
"""

JD = """Product Analyst
Mandatory
- SQL
- Python
- Kubernetes
"""


def category(report, key):
    return next(c for c in report["categories"] if c["id"] == key)


class ContentScoreTests(unittest.TestCase):
    def test_weights_are_the_published_set_and_total_100(self):
        self.assertEqual(CATEGORY_WEIGHTS, {"contact": 5, "formatting": 10, "summary": 10, "keywords": 20,
                                            "experience": 20, "impact_metrics": 20, "skills": 10,
                                            "education": 5})
        self.assertEqual(sum(CATEGORY_WEIGHTS.values()), 100)

    def test_total_is_the_weighted_sum_of_the_categories(self):
        report = score_content(STRONG, JD)
        weighted = sum(c["weight"] * c["score"] for c in report["categories"]) / 100
        self.assertAlmostEqual(report["score"], weighted, delta=1)

    def test_strong_resume_beats_weak_and_says_why(self):
        strong, weak = score_content(STRONG, JD), score_content(WEAK, JD)
        self.assertEqual(strong["band"], "strong")
        self.assertEqual(weak["band"], "needs_work")
        self.assertEqual(len(weak["top_improvements"]), 3)
        points = [i["points"] for i in weak["top_improvements"]]
        self.assertEqual(points, sorted(points, reverse=True))
        self.assertIn("1 of 2 bullets say", str(category(weak, "experience")["checks"]))

    def test_without_a_job_description_keywords_are_left_out_and_said_so(self):
        report = score_content(STRONG)
        self.assertIsNone(category(report, "keywords")["score"])
        self.assertIn("not scored", report["skipped"])
        others = [c for c in report["categories"] if c["score"] is not None]
        expected = sum(c["weight"] * c["score"] for c in others) / sum(c["weight"] for c in others)
        self.assertAlmostEqual(report["score"], expected, delta=1)

    def test_same_text_always_scores_the_same(self):
        self.assertEqual(score_content(STRONG, JD), score_content(STRONG, JD))

    def test_empty_text_is_refused(self):
        self.assertFalse(score_content("  ")["success"])

    def test_summary_length_boundaries(self):
        low, high = SUMMARY_CHARS
        for length, ok in ((low - 1, False), (low, True), (high, True), (high + 1, False)):
            with self.subTest(length=length):
                report = score_content("Summary\n" + "a" * length)
                self.assertEqual(category(report, "summary")["checks"][0]["status"], "pass" if ok else "warn")

    def test_bullet_length_boundaries(self):
        low, high = BULLET_CHARS
        for length, ok in ((low - 1, False), (low, True), (high, True), (high + 1, False)):
            with self.subTest(length=length):
                bullet = ("Built " + "ab " * 100)[:length - 1] + "x"
                report = score_content("Experience\n- " + bullet)
                self.assertIn(f"{int(ok)} of 1 bullets are", category(report, "experience")["checks"][2]["detail"])

    def test_skill_count_boundaries(self):
        low, high = SKILL_COUNT
        for count, ok in ((low - 1, False), (low, True), (high, True), (high + 1, False)):
            with self.subTest(count=count):
                report = score_content("Skills\n" + ", ".join(f"Skill{i}" for i in range(count)))
                self.assertEqual(category(report, "skills")["checks"][0]["status"], "pass" if ok else "warn")

    def test_skill_labels_are_not_counted_as_skills(self):
        self.assertEqual(listed_skills(["- Languages: Python, SQL", "Tools: Jira | Figma", "python"]),
                         ["Python", "SQL", "Jira", "Figma"])

    def test_github_is_only_asked_of_developer_roles(self):
        labels = lambda jd: [c["label"] for c in category(score_content(STRONG, jd), "contact")["checks"]]
        self.assertNotIn("GitHub", labels(JD))
        self.assertIn("GitHub", labels("Backend Developer\nMandatory\n- Python"))


class CoachGuardTests(unittest.TestCase):
    def _advise(self, text):
        report = score_content(WEAK, JD)
        add_advice(report, lambda findings, resume: [{"index": 0, "text": text}], WEAK, JD)
        return report["top_improvements"][0].get("advice")

    def test_plain_advice_is_kept(self):
        self.assertEqual(self._advise("Say what changed because of your reports."),
                         "Say what changed because of your reports.")

    def test_invented_figures_and_skills_are_dropped(self):
        self.assertIsNone(self._advise("Say you cut costs by 37%."))
        self.assertIsNone(self._advise("Add Terraform to your skills."))

    def test_a_failing_model_changes_nothing(self):
        report = score_content(WEAK, JD)
        before = report["score"]

        def broken(*_):
            raise RuntimeError("quota")

        add_advice(report, broken, WEAK, JD)
        self.assertEqual(report["score"], before)
        self.assertNotIn("advice", report["top_improvements"][0])


class RecruiterFlagTests(unittest.TestCase):
    def ids(self, text):
        return [f["id"] for f in recruiter_flags(text)["flags"]]

    def test_each_personal_detail_is_flagged_without_copying_its_value(self):
        text = ("Date of Birth: 01/02/1998\nMarital Status: Single\nReligion: X\nFather's Name: R Sharma\n"
                "PAN ABCDE1234F\nExpected CTC: 18 LPA\nReferences available on request\nI led the team")
        result = recruiter_flags(text)
        self.assertEqual([f["id"] for f in result["flags"]],
                         ["date_of_birth", "marital_status", "religion", "family_names", "id_numbers",
                          "salary", "references_line", "first_person"])
        self.assertEqual(result["checked"], TOTAL_CHECKS)
        self.assertEqual(TOTAL_CHECKS, 9)
        for value in ("1998", "ABCDE1234F", "R Sharma", "18 LPA"):
            self.assertNotIn(value, str(result))

    def test_ordinary_resume_wording_is_not_flagged(self):
        text = ("Studied comparative religion and salary structures.\nCleared CFA Level I and Phase I trials.\n"
                "ME in Mechanical Engineering. Led the passport application redesign.")
        self.assertEqual(self.ids(text), [])

    def test_readability_score_ignores_the_flags(self):
        clean = b"Priya Sharma\npriya@example.com\nExperience\nBuilt it 03/2020 - 04/2021\nEducation\nMBA\nSkills\nSQL"
        flagged = clean + b"\nDate of Birth: 01/02/1998"
        a, b = analyze_parse_readability(clean, "r.txt"), analyze_parse_readability(flagged, "r.txt")
        self.assertEqual(a["score"], b["score"])
        self.assertEqual([f["id"] for f in b["recruiter"]["flags"]], ["date_of_birth"])


def pdf_with_table(rows):
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    table = Table(rows)
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    SimpleDocTemplate(buf).build([Paragraph(t, styles["Normal"]) for t in
                                  ("Priya Sharma", "priya@example.com", "Skills")] + [table])
    return buf.getvalue()


class NameCheckTests(unittest.TestCase):
    def name_of(self, text):
        report = analyze_parse_readability(text.encode(), "r.txt")
        return report["extracted"]["name"], [f["id"] for f in report["findings"]]

    def test_name_is_read_from_a_pipe_separated_header(self):
        name, ids = self.name_of("Priya Sharma | priya@example.com\nSenior Data Analyst\nExperience\nx")
        self.assertEqual(name, "Priya Sharma")

    def test_section_heading_is_not_a_merged_name(self):
        _, ids = self.name_of("priya@example.com\nEXPERIENCE\nBuilt it")
        self.assertNotIn("name_merged", ids)

    def test_merged_mixed_case_name_is_flagged(self):
        _, ids = self.name_of("PriyaSharma\nSenior Data Analyst\npriya@example.com")
        self.assertIn("name_merged", ids)

    def test_merged_capital_name_is_still_flagged(self):
        _, ids = self.name_of("PRIYASHARMA\npriya@example.com")
        self.assertIn("name_merged", ids)


class SkillsTableTests(unittest.TestCase):
    def ids(self, rows):
        report = analyze_parse_readability(pdf_with_table(rows), "resume.pdf")
        return [f["id"] for f in report["findings"]]

    def test_grid_of_single_skills_is_flagged(self):
        rows = [["Python", "SQL", "Excel"], ["Tableau", "Jira", "Figma"]]
        self.assertIn("skills_table_flattened", self.ids(rows))

    def test_category_table_with_commas_is_not_flagged(self):
        rows = [["Languages", "Python, SQL, Java"], ["Tools", "Excel, Tableau, Jira"]]
        self.assertNotIn("skills_table_flattened", self.ids(rows))


if __name__ == "__main__":
    unittest.main()
