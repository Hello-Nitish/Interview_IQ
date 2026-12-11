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
  L5  The offline readiness (40 + 0.45 x match) and default composite inputs (65, 70) were shown
      as measured scores; the PDFs printed an invented decision, readiness 70 and culture 75.
  L4  The header named the selected preset, not the role that was analysed.
  O8  The telemetry tooltip carried the full device driver string.
  S2  The Gemini key was always saved to localStorage; now only on 'Remember this key'.
  F1  Pipeline calls ignored HTTP errors and continued with undefined results.
  P1  Found by property tests: the rewrite guard rejected a faithful rewrite when the source word
      carried punctuation ('Python.' vs 'Python').
  P2  Found by property tests: '#1 ranked' and '#A' lost their '#' (read as markdown headings).
  K1  The keyword report matched whole JD sentences as one phrase, so 'Hands-on proficiency with
      Docker, Kubernetes ...' style requirements were nearly always 'Missing' (0% next to a 60% fit).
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


class L5ReadinessHonestyTests(unittest.TestCase):
    def test_offline_fit_labels_its_readiness_as_an_estimate(self):
        from agents.fit_analyzer import FitAnalyzerAgent
        fit = FitAnalyzerAgent()._generate_failsafe_fit(
            {"name": "Priya", "technical_skills": ["Python"]},
            {"role_title": "Engineer", "mandatory_skills": ["Python", "SQL"]})
        self.assertEqual(fit["placement_readiness_basis"], "offline_estimate")
        self.assertIn("Offline estimate", fit["placement_readiness_note"])

    def test_feedback_records_assumed_inputs_without_changing_the_formula(self):
        from agents.feedback_agent import FeedbackAgent
        fb = FeedbackAgent()._generate_failsafe_unified_feedback({}, {}, unified_topics=[])
        self.assertTrue(fb["score_inputs"]["fit_score_assumed"])
        self.assertTrue(fb["score_inputs"]["test_score_assumed"])
        self.assertEqual(fb["overall_readiness_score"], round(0.45 * 65.0 + 0.55 * 70.0, 1))

    def test_composite_uses_the_technical_match_shown_on_screen(self):
        from agents.feedback_agent import FeedbackAgent
        fit = {"technical_match_pct": 40.0, "placement_readiness_score": 58.0,
               "placement_readiness_basis": "offline_estimate"}
        fb = FeedbackAgent()._generate_failsafe_unified_feedback(fit, {"percentage": 60.0}, unified_topics=[])
        self.assertEqual(fb["overall_readiness_score"], round(0.45 * 40.0 + 0.55 * 60.0, 1))
        self.assertEqual(fb["fit_score"], 40.0)
        self.assertFalse(fb["score_inputs"]["fit_score_assumed"])
        # A technical match of 0 is a measured value, not a missing one.
        self.assertEqual(FeedbackAgent._fit_input({"technical_match_pct": 0.0}), (0.0, False))
        self.assertEqual(FeedbackAgent._fit_input({"technical_rating": {"technical_match_pct": "80%"}}), (80.0, False))

    def test_pdfs_print_missing_values_as_missing(self):
        from utils.pdf_exporter import PDFDossierExporter
        fit_text = _pdf_text(PDFDossierExporter.generate_fit_report_pdf({}, candidate_name="Priya"))
        for invented in ("SHORTLIST", "Associate Business Analyst", "70.0%", "75.0%"):
            self.assertNotIn(invented, fit_text)
        self.assertIn("NOT DECIDED", fit_text)
        self.assertIn("Not scored", fit_text)
        dossier_text = _pdf_text(PDFDossierExporter.generate_dossier_pdf({"candidate_name": "Priya"}))
        self.assertNotIn("SHORTLIST", dossier_text)
        self.assertIn("Not scored", dossier_text)

    def test_fit_report_marks_an_offline_readiness(self):
        from utils.pdf_exporter import PDFDossierExporter
        text = _pdf_text(PDFDossierExporter.generate_fit_report_pdf(
            {"placement_readiness_score": 58.0, "placement_readiness_basis": "offline_estimate"}))
        self.assertIn("58.0%", text)
        self.assertIn("Offline estimate", text)


class UiSourceGuardTests(unittest.TestCase):
    """Source-level checks on the shipped UI (no browser harness in this suite)."""

    @classmethod
    def setUpClass(cls):
        cls.html = _html()

    def test_s2_key_is_stored_only_when_remember_is_ticked(self):
        self.assertIn('id="rememberKeyInput"', self.html)
        self.assertIn('if (document.getElementById("rememberKeyInput").checked) {', self.html)
        self.assertIn("function forgetApiKey()", self.html)
        self.assertEqual(self.html.count('localStorage.setItem("interviewiq_api_key"'), 1)

    def test_f1_pipeline_calls_check_http_status(self):
        self.assertIn("const readJson = async (r) =>", self.html)
        # Only key validation reads its 4xx body directly (it reports {valid, message}).
        self.assertEqual(self.html.count(".then(r => r.json())"), 1)

    def test_l4_breadcrumb_follows_the_analysed_role(self):
        self.assertIn("function syncRoleLabel()", self.html)
        self.assertEqual(self.html.count("syncRoleLabel();"), 2)

    def test_o8_device_tooltip_is_trimmed(self):
        self.assertIn("devName.length > 48", self.html)


class K1SentenceRequirementTests(unittest.TestCase):
    RESUME = ("Priya Sharma\nSkills\n- Languages: Python, SQL\n- Databases: PostgreSQL, Redis\n"
              "Experience\n- Designed gRPC contracts between services.\n")

    def _rows(self, jd):
        from utils.keyword_coverage import analyze_keyword_coverage
        report = analyze_keyword_coverage(self.RESUME, "Mandatory:\n" + jd)
        return {r["keyword"]: r for r in report["mandatory"]["keywords"]}, report

    def test_or_requirement_needs_one_named_skill(self):
        rows, _ = self._rows("- 3+ years experience with Go or Python in production\n")
        row = rows["3+ years experience with Go or Python in production"]
        self.assertEqual(row["status"], "found")
        self.assertEqual(row["match"], "any")

    def test_some_named_skills_found_is_partial(self):
        rows, report = self._rows("- Experience designing RESTful APIs and gRPC contracts\n")
        row = rows["Experience designing RESTful APIs and gRPC contracts"]
        self.assertEqual(row["status"], "partial")
        self.assertEqual({t["term"]: t["found"] for t in row["terms"]}, {"gRPC": True, "RESTful APIs": False})
        self.assertEqual(report["summary"]["keyword_coverage_pct"], 50.0)

    def test_words_that_look_like_languages_are_not_languages(self):
        from utils.keyword_coverage import _terms_in_requirement, _vocabulary, load_synonym_map
        vocab = _vocabulary(load_synonym_map())
        terms = lambda text: [t for t, _ in _terms_in_requirement(text, vocab, load_synonym_map())]
        self.assertEqual(terms("Go-to-market collaboration with sales teams"), [])
        self.assertEqual(terms("C-level stakeholder communication"), [])
        self.assertEqual(sorted(terms("Strong C++ and Go skills")), ["C++", "Go"])
        self.assertNotIn("C", terms("Strong C++ skills"))

    def test_sentence_without_a_named_skill_is_left_for_review(self):
        rows, _ = self._rows("- Collaborate across many global teams on long term roadmaps\n")
        row = next(iter(rows.values()))
        self.assertEqual(row["status"], "not_scored")
        self.assertIn("Review this requirement by hand", row["note"])


class P1P2PropertyFindingTests(unittest.TestCase):
    def test_guard_ignores_punctuation_around_source_words(self):
        from utils.bullet_review import guard_rewrite
        self.assertIsNone(guard_rewrite("Built the billing service in Python.", "Rebuilt the billing service in Python"))
        self.assertIsNone(guard_rewrite("Used +A0 tooling", "Used +A0 tooling"))
        self.assertIsNotNone(guard_rewrite("Built it in Python.", "Built it in Python at Stripe"))

    def test_hash_without_a_space_is_not_a_markdown_heading(self):
        from utils.heuristic_extractors import clean_lines
        text = "\n".join(["#1 ranked analyst", "#A", "# Real Heading", "## Sub"])
        self.assertEqual(clean_lines(text), ["#1 ranked analyst", "#A", "Real Heading", "Sub"])


class S8EmptySessionTests(unittest.TestCase):
    def test_creating_an_orchestrator_writes_no_session(self):
        """Every app launch used to write an empty 'Candidate' session (file and database row)."""
        import tempfile
        from orchestrator.orchestrator import Orchestrator
        from utils.session_manager import SessionManager
        original_dir = SessionManager.SESSIONS_DIR
        with tempfile.TemporaryDirectory() as tmp:
            SessionManager.SESSIONS_DIR = tmp
            try:
                before = DatabaseManager.list_sessions(limit=200)
                orch = Orchestrator()
                self.assertTrue(orch.session_id.startswith("session_"))
                self.assertEqual(os.listdir(tmp), [])
                self.assertEqual(len(DatabaseManager.list_sessions(limit=200)), len(before))
                SessionManager.save_session(orch.session_id, orch.state)  # the first real save writes it
                self.assertEqual(len(os.listdir(tmp)), 1)
            finally:
                SessionManager.SESSIONS_DIR = original_dir


if __name__ == "__main__":
    unittest.main()
