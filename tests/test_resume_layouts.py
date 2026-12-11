"""
tests/test_resume_layouts.py
Faults found by running synthetic resumes with known contents through the app (2026-12-10).
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import os
import unittest

from utils.heuristic_extractors import extract_contact, extract_name, skill_in_text, split_sections
from utils.rubric_packs import detect_pack


class ResumeLayoutRegressions(unittest.TestCase):
    def test_year_range_is_not_a_phone_number(self):
        text = "Systems Engineer, Contoso (2018 - 2021)\n+44 7911 123456"
        self.assertEqual(extract_contact(text)["phone"], "+44 7911 123456")
        self.assertEqual(extract_contact("Contoso 2018 - 2021")["phone"], "")

    def test_initials_and_r_and_d_are_not_the_r_language(self):
        for text in ("Father's Name: R. Iyer", "A. R. Rahman", "Led R&D hiring"):
            self.assertFalse(skill_in_text("R", text), text)
        for text in ("Skills: Python, R, SQL", "Python/R", "Analysis in R."):
            self.assertTrue(skill_in_text("R", text), text)

    def test_headings_without_spaces_from_ocr(self):
        sections = split_sections(["CORECOMPETENCIES", "Recruitment", "WORKHISTORY", "HR Partner"])
        self.assertEqual(sections["skills"], ["Recruitment"])
        self.assertEqual(sections["experience"], ["HR Partner"])

    def test_academic_qualifications_is_an_education_heading(self):
        self.assertIn("education", split_sections(["ACADEMIC QUALIFICATIONS", "B.E. 2025"]))

    def test_joined_name_from_ocr(self):
        self.assertEqual(extract_name(["MeeraNair", "meera.nair@example.com"]), "Meera Nair")
        self.assertEqual(extract_name(["McDonald", "x@example.com"]), None)

    def test_everyday_words_do_not_select_a_rubric_pack(self):
        for jd in ("Data Engineer on GCP: data management and the HTTP protocol.",
                   "HR Manager: contract renewals, compliance and regulatory filings.",
                   "Security Analyst: audit, risk management and the application portfolio."):
            self.assertIsNone(detect_pack(jd), jd)
        self.assertEqual(detect_pack("Internal Auditor: audit, IFRS, GAAP.")["id"], "finance")

    def test_keyword_requirement_text_is_not_cut_off(self):
        page = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "dist", "index.html")
        with open(page, encoding="utf-8") as fh:
            html = fh.read()
        row = html.split("escapeHtml(k.keyword)}</span>", 1)[0].rsplit("<span", 1)[1]
        self.assertNotIn("truncate", row)  # a requirement must be readable in full


if __name__ == "__main__":
    unittest.main()
