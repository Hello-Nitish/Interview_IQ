"""Tests for utils.keyword_coverage and the /api/analysis/keyword-coverage endpoint. Synthetic data only."""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import unittest

from test_uat_regression import _asgi
from utils.keyword_coverage import _stem, analyze_keyword_coverage

RESUME = """Jordan Testwell
jordan@example.com
Summary
Analyst who builds PowerBI dashboards.
Experience
Data Analyst, Acme 2020 - 2023
- Managed a team of 4 and wrote Structured Query Language reports
- Built REST APIs in Node JS
Skills
Python, AWS, Excel
Education
MBA, Example University 2018"""

JD = """Data Analyst
Mandatory:
- 3+ years of SQL experience
- Power BI dashboards
- Team management
- Kubernetes operations
- Strong communication skills
Preferred:
- Master of Business Administration
- Docker
- Node.js
- REST APIs
"""


def _row(group, keyword):
    for row in group["keywords"]:
        if row["keyword"] == keyword:
            return row
    raise AssertionError(f"{keyword!r} not in report: {[r['keyword'] for r in group['keywords']]}")


class SynonymAndStemmingTests(unittest.TestCase):
    def test_stemming_joins_manage_and_management(self):
        self.assertEqual(_stem("management"), _stem("manage"))
        self.assertEqual(_stem("managed"), _stem("managing"))

    def test_abbreviation_matches_full_form_both_ways(self):
        report = analyze_keyword_coverage(RESUME, JD)
        self.assertEqual(_row(report["preferred"], "Master of Business Administration")["status"], "found")

    def test_powerbi_spelling_matches_power_bi(self):
        report = analyze_keyword_coverage(RESUME, JD)
        self.assertEqual(_row(report["mandatory"], "Power BI dashboards")["status"], "found")

    def test_node_js_spellings_match(self):
        report = analyze_keyword_coverage(RESUME, JD)
        self.assertEqual(_row(report["preferred"], "Node.js")["status"], "found")

    def test_word_be_does_not_trigger_a_degree_synonym(self):
        resume = "Experience\nI will be ready to start.\nEducation\nB.Sc. Physics 2019"
        jd = "Mandatory:\n- Bachelor of Technology"
        report = analyze_keyword_coverage(resume, jd)
        self.assertEqual(_row(report["mandatory"], "Bachelor of Technology")["status"], "missing")


class CoverageReportTests(unittest.TestCase):
    def setUp(self):
        self.report = analyze_keyword_coverage(RESUME, JD)

    def test_found_keyword_reports_section_and_line(self):
        # Matching uses 'SQL experience'; the report shows the JD's own wording, years included (N4).
        row = _row(self.report["mandatory"], "3+ years of SQL experience")
        self.assertEqual(row["status"], "found")
        self.assertEqual(row["locations"][0]["section"], "experience")
        self.assertIn("Structured Query Language", row["locations"][0]["excerpt"])
        self.assertIsInstance(row["locations"][0]["line"], int)

    def test_missing_keyword_has_no_locations(self):
        row = _row(self.report["mandatory"], "Kubernetes operations")
        self.assertEqual(row["status"], "missing")
        self.assertEqual(row["locations"], [])

    def test_reordered_phrase_is_missing_by_design(self):
        # 'Team management' does not match 'Managed a team': phrase matching is strict on order.
        self.assertEqual(_row(self.report["mandatory"], "Team management")["status"], "missing")

    def test_stop_word_only_requirement_is_not_scored(self):
        jd = "Mandatory:\n- Strong skills\n- Python"
        report = analyze_keyword_coverage("Skills\nPython", jd)
        self.assertEqual(_row(report["mandatory"], "Strong skills")["status"], "not_scored")
        self.assertEqual(report["mandatory"]["not_scored"], 1)

    def test_percentages_exclude_not_scored_rows(self):
        jd = "Mandatory:\n- Strong skills\n- Python\n- Docker"
        report = analyze_keyword_coverage("Skills\nPython", jd)
        group = report["mandatory"]
        self.assertEqual(group["found"], 1)
        self.assertEqual(group["missing"], 1)
        self.assertEqual(group["coverage_pct"], 50.0)

    def test_summary_counts_match_groups(self):
        summary = self.report["summary"]
        found = self.report["mandatory"]["found"] + self.report["preferred"]["found"]
        scored = (self.report["mandatory"]["found"] + self.report["mandatory"]["missing"]
                  + self.report["preferred"]["found"] + self.report["preferred"]["missing"])
        self.assertEqual(summary["found"], found)
        self.assertEqual(summary["scored"], scored)
        self.assertEqual(summary["keyword_coverage_pct"], round(found / scored * 100, 1))

    def test_phrase_split_across_lines_does_not_match(self):
        # A phrase with no named skill term must sit on one line.
        resume = "Skills\nTeam\nleadership"
        jd = "Mandatory:\n- Team leadership"
        report = analyze_keyword_coverage(resume, jd)
        self.assertEqual(_row(report["mandatory"], "Team leadership")["status"], "missing")

    def test_named_skill_in_a_requirement_is_credited_on_its_own(self):
        # 'REST APIs' names the skill REST; a resume line listing REST counts for it.
        report = analyze_keyword_coverage("Skills\nREST\nAPIs", "Mandatory:\n- REST APIs")
        row = _row(report["mandatory"], "REST APIs")
        self.assertEqual(row["status"], "found")
        self.assertEqual([t["term"] for t in row["terms"]], ["REST"])

    def test_all_caps_skill_line_is_still_matched(self):
        # 'SQL' is all caps and short, so the section parser sees it as a heading; it must still match.
        report = analyze_keyword_coverage("Skills\nSQL, AWS", "Mandatory:\n- SQL")
        row = _row(report["mandatory"], "SQL")
        self.assertEqual(row["status"], "found")
        self.assertEqual(row["locations"][0]["line"], 2)

    def test_empty_inputs_fail_cleanly(self):
        self.assertFalse(analyze_keyword_coverage("", JD)["success"])
        self.assertFalse(analyze_keyword_coverage(RESUME, "   ")["success"])

    def test_report_has_no_score_fields_beyond_coverage(self):
        # The note is free text and may mention the composite; the report itself must not carry one.
        self.assertEqual(set(self.report), {"success", "summary", "mandatory", "preferred"})
        self.assertEqual(set(self.report["summary"]), {"scored", "found", "keyword_coverage_pct", "note"})


class KeywordCoverageEndpointTests(unittest.TestCase):
    def test_returns_report_for_valid_input(self):
        status, _, data = _asgi("POST", "/api/analysis/keyword-coverage",
                                body={"resume_text": RESUME, "jd_text": JD})
        self.assertEqual(status, 200)
        self.assertTrue(data["success"])
        self.assertIn("keyword_coverage_pct", data["summary"])

    def test_missing_fields_are_rejected(self):
        status, _, data = _asgi("POST", "/api/analysis/keyword-coverage", body={"resume_text": RESUME})
        self.assertEqual(status, 400)

    def test_oversized_text_is_rejected(self):
        status, _, _ = _asgi("POST", "/api/analysis/keyword-coverage",
                             body={"resume_text": "a" * 200_001, "jd_text": JD})
        self.assertEqual(status, 413)


if __name__ == "__main__":
    unittest.main()
