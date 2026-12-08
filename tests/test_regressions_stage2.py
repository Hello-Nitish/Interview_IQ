"""
tests/test_regressions_stage2.py
Regression tests for the Stage 2 defect fixes (2026-12-08).

  C1  Restored sessions showed an empty curriculum: the orchestrator stores the plan as
      state['curriculum_plan'] but the UI read state['curriculum'].
  C2  Saved checklist progress never reached the UI after a restore: it lives in the
      curriculum_plans table and the session-load route did not return it.
  C3  PDF dossier and fit report put names, roles and LLM text into ReportLab markup unescaped:
      'R&D <Lead> Priya' printed as 'R&D; Priya', and a resume could inject markup.
  C4  The dossier read the question bank but never printed it (no question-bank section).
  C5  The fit report printed a made-up candidate id ('DM274094') when none was known.
  C6  PDFs whose bullets have no Unicode mapping extracted as '(cid:127)' junk.
  O5  A JD title line 'FinTech Global - Senior Python Engineer' became the whole role, and the
      company stayed at the default.
  N4  The keyword report showed 'SQL experience' for the requirement '3+ years of SQL experience'.
  L3  A GET to a POST-only API route returned an HTML 404 instead of 405.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import os
import unittest

from sidecar import server
from test_uat_regression import _asgi
from utils.database import DatabaseManager

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _html():
    with open(os.path.join(ROOT, "frontend", "dist", "index.html"), encoding="utf-8") as fh:
        return fh.read()


class C1C2CurriculumRestoreTests(unittest.TestCase):
    SESSION = "stage2-restore-session"

    def setUp(self):
        server.EXPECTED_BEARER_TOKEN = None
        DatabaseManager.init_db()
        plan = {"days": [{"day_number": 1, "activities": ["Read", "Practise"]}]}
        DatabaseManager.save_session_state(self.SESSION, {"candidate_name": "Priya", "curriculum_plan": plan})
        DatabaseManager.save_curriculum_plan(self.SESSION, plan)
        DatabaseManager.toggle_curriculum_task(self.SESSION, 1, "task_0_1", True)

    def test_session_load_returns_saved_checklist_progress(self):
        status, _, data = _asgi("GET", f"/api/sessions/{self.SESSION}")
        self.assertEqual(status, 200)
        self.assertEqual(data["curriculum_progress"]["checked_items"], ["task_0_1"])
        self.assertIn("curriculum_plan", data["state"])

    def test_ui_restore_reads_curriculum_plan_and_applies_checks(self):
        html = _html()
        self.assertIn("res.state.curriculum_plan || res.state.curriculum", html)
        self.assertIn("res.curriculum_progress", html)
        self.assertIn("appState.curriculumChecked.has(taskId)", html)


def _pdf_text(pdf_bytes):
    from utils.document_parser import DocumentParser
    return DocumentParser.extract_text_from_bytes(pdf_bytes, "out.pdf")["text"]


class C3C4C5PdfExportTests(unittest.TestCase):
    def test_dossier_prints_markup_characters_as_written(self):
        from utils.pdf_exporter import PDFDossierExporter
        text = _pdf_text(PDFDossierExporter.generate_dossier_pdf({
            "candidate_name": "R&D <Lead> Priya", "jd_analysis": {"role_title": "Engineer <Ops> & QA"}}))
        self.assertIn("R&D <Lead> Priya", text)
        self.assertIn("Engineer <Ops> & QA", text)

    def test_fit_report_prints_markup_characters_and_no_fake_id(self):
        from utils.pdf_exporter import PDFDossierExporter
        text = _pdf_text(PDFDossierExporter.generate_fit_report_pdf(
            {"executive_narrative": "Strong <b>fit</b> & clear gaps"}, candidate_name="A <script>", role_title="R&D"))
        self.assertIn("A <script>", text)
        self.assertNotIn("DM274094", text)

    def test_dossier_has_a_question_bank_section(self):
        from utils.pdf_exporter import PDFDossierExporter
        state = {"candidate_name": "Priya", "question_bank": {
            "technical_questions": [{"question": "Explain MVCC."}, {"question": "Shard a users table."},
                                    {"question": "Third question"}],
            "behavioral_questions": [{"question": "Describe a conflict."}]}}
        text = _pdf_text(PDFDossierExporter.generate_dossier_pdf(state))
        self.assertIn("4. Interview Question Bank", text)
        self.assertIn("Technical (3 questions)", text)
        self.assertIn("Explain MVCC.", text)
        self.assertNotIn("Third question", text)  # two samples per group
        self.assertIn("Behavioral (1 question)", text)

    def test_dossier_without_questions_says_so(self):
        from utils.pdf_exporter import PDFDossierExporter
        text = _pdf_text(PDFDossierExporter.generate_dossier_pdf({"candidate_name": "Priya"}))
        self.assertIn("No question bank was generated in this session.", text)


class C6UnmappedGlyphTests(unittest.TestCase):
    def test_cid_placeholders_are_removed_and_counted(self):
        from utils.document_parser import DocumentParser
        clean, stats = DocumentParser._normalize_with_stats("(cid:127) Built a model\nled (cid:3) team")
        self.assertEqual(clean, "- Built a model\nled team")
        self.assertEqual(stats["icon_glyphs"], 2)

    def test_dossier_bullets_read_back_without_placeholders(self):
        from utils.pdf_exporter import PDFDossierExporter
        text = _pdf_text(PDFDossierExporter.generate_dossier_pdf(
            {"candidate_name": "Priya", "question_bank": {"technical_questions": [{"question": "Explain MVCC."}]}}))
        self.assertNotIn("(cid:", text)
        self.assertIn("- Explain MVCC.", text)


class O5JdTitleLineTests(unittest.TestCase):
    def test_company_and_role_are_split(self):
        from utils.heuristic_extractors import extract_jd_company, extract_jd_role
        lines = ["FinTech Global - Senior Python Infrastructure Engineer", "Mandatory:", "- Python"]
        self.assertEqual(extract_jd_role(lines, "Role"), "Senior Python Infrastructure Engineer")
        self.assertEqual(extract_jd_company(lines, "Company"), "FinTech Global")

    def test_role_first_forms(self):
        from utils.heuristic_extractors import split_title_line
        self.assertEqual(split_title_line("Senior Data Analyst | Flipkart"), ("Flipkart", "Senior Data Analyst"))
        self.assertEqual(split_title_line("Data Engineer at Swiggy"), ("Swiggy", "Data Engineer"))

    def test_specialty_suffix_and_plain_titles_are_not_split(self):
        from utils.heuristic_extractors import extract_jd_role, split_title_line
        self.assertIsNone(split_title_line("Senior Software Engineer - Backend"))
        self.assertIsNone(split_title_line("Lead Engineer - Platform Architect"))
        self.assertEqual(extract_jd_role(["Senior Software Engineer - Backend"], "Role"),
                         "Senior Software Engineer - Backend")

    def test_labelled_company_still_wins(self):
        from utils.heuristic_extractors import extract_jd_company
        lines = ["FinTech Global - Senior Python Engineer", "Company: Acme Payments"]
        self.assertEqual(extract_jd_company(lines, "Company"), "Acme Payments")


class N4YearsLabelTests(unittest.TestCase):
    def test_requirement_keeps_years_for_display_and_matches_on_skill(self):
        from utils.heuristic_extractors import extract_jd_requirements
        mandatory, _ = extract_jd_requirements(["Mandatory:", "- 3+ years of SQL experience"])
        self.assertEqual(mandatory[0]["requirement"], "SQL experience")
        self.assertEqual(mandatory[0]["label"], "3+ years of SQL experience")
        self.assertEqual(mandatory[0]["min_years"], 3)

    def test_keyword_report_shows_the_full_label(self):
        from utils.keyword_coverage import analyze_keyword_coverage
        result = analyze_keyword_coverage("Skills\nSQL", "Mandatory:\n- 3+ years of SQL experience")
        keywords = [row["keyword"] for group in result.values() if isinstance(group, dict)
                    for row in group.get("keywords", [])]
        self.assertIn("3+ years of SQL experience", keywords)


class L3MethodNotAllowedTests(unittest.TestCase):
    def setUp(self):
        server.EXPECTED_BEARER_TOKEN = None

    def test_get_on_post_only_route_is_405_with_allow_header(self):
        status, headers, data = _asgi("GET", "/api/pipeline/onboard")
        self.assertEqual(status, 405)
        self.assertIn("error", data)
        self.assertIn("POST", headers.get("allow", ""))

    def test_unknown_api_route_is_json_404(self):
        status, _, data = _asgi("GET", "/api/does-not-exist")
        self.assertEqual(status, 404)
        self.assertIn("error", data)


if __name__ == "__main__":
    unittest.main()
