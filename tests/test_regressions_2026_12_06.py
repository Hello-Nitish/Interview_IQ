"""
tests/test_regressions_2026_12_06.py
Regression tests for defects found by the 2026-12-06 SOP cleanup pass.

  B1  malformed JSON returned HTTP 500 on most POST routes (should be 400)
  B2  JSON request bodies had no size cap (should be 413)
  B3  /api/parse/document accepted any file type (should be 415)
  B4  /api/export/pdf with no analysis returned a blank PDF (should be 400)
  B5  curriculum toggle stored unknown task IDs and reported success (should be an error)
  B6  curriculum toggle returned 500 on a non-integer day_number (should be 400)
  B7  section splitter dropped unrecognised all-caps lines such as 'SQL'
  B8  company lookup mapped other firms to a curated profile (BCG -> McKinsey)
  B9  curriculum UI ignored 'activities' (no checkboxes for real plans), reported a rejected
      toggle as saved, kept a dead handler, and offered .doc in pickers the API rejects
  B10 Go: sidecar startup deadlocked on timeout; token fallback was predictable; token on argv;
      LoadSession did not escape the session id; a failed resume read reported success
      (Go tests live in internal/sidecar/*_test.go and app_test.go)
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import asyncio
import base64
import json
import os
import unittest

from sidecar import server
from test_uat_regression import _asgi
from utils.database import DatabaseManager
from utils.heuristic_extractors import split_sections


def _post_raw(path, raw: bytes, content_type="application/json"):
    """Sends raw bytes to the ASGI app. Returns (status, data)."""
    headers = [(b"content-type", content_type.encode("ascii")),
               (b"content-length", str(len(raw)).encode("ascii"))]
    scope = {"type": "http", "http_version": "1.1", "method": "POST", "path": path,
             "raw_path": path.encode("ascii"), "query_string": b"", "headers": headers, "state": {}}
    sent = []

    async def send(msg):
        sent.append(msg)

    async def receive():
        return {"type": "http.request", "body": raw, "more_body": False}

    asyncio.run(server.app(scope, receive, send))
    status = 500
    parts = []
    for msg in sent:
        if msg["type"] == "http.response.start":
            status = msg["status"]
        elif msg["type"] == "http.response.body":
            parts.append(msg.get("body", b""))
    try:
        data = json.loads(b"".join(parts).decode("utf-8"))
    except Exception:
        data = None
    return status, data


POST_ROUTES = [
    "/api/auth/validate-key",
    "/api/pipeline/onboard",
    "/api/pipeline/fit-analysis",
    "/api/pipeline/question-bank",
    "/api/pipeline/online-test",
    "/api/pipeline/score-test",
    "/api/pipeline/feedback",
    "/api/pipeline/curriculum",
    "/api/curriculum/toggle-task",
    "/api/voice/transcribe",
    "/api/voice/analyze",
    "/api/semantic/similarity",
    "/api/export/pdf",
    "/api/analysis/keyword-coverage",
    "/api/analysis/content-score",
]


class B1MalformedJsonTests(unittest.TestCase):
    def test_every_json_route_returns_400_for_malformed_body(self):
        for path in POST_ROUTES:
            with self.subTest(route=path):
                status, _ = _post_raw(path, b"{not json")
                self.assertEqual(status, 400, f"{path} returned {status} for malformed JSON")


class B2BodySizeCapTests(unittest.TestCase):
    def test_oversized_json_body_is_rejected_with_413(self):
        big = b'{"resume_text": "' + b"a" * (5 * 1024 * 1024) + b'"}'
        status, _ = _post_raw("/api/pipeline/onboard", big)
        self.assertEqual(status, 413)


class B3FileTypeAllowListTests(unittest.TestCase):
    def test_executable_upload_is_rejected_with_415(self):
        payload = base64.b64encode(b"MZ\x90\x00 binary").decode("ascii")
        status, _, data = _asgi("POST", "/api/parse/document",
                                body={"filename": "setup.exe", "file_base64": payload})
        self.assertEqual(status, 415)

    def test_allowed_text_upload_still_accepted(self):
        payload = base64.b64encode(b"Priya Sharma\nMBA candidate. Python, SQL.").decode("ascii")
        status, _, _ = _asgi("POST", "/api/parse/document",
                             body={"filename": "resume.txt", "file_base64": payload})
        self.assertEqual(status, 200)


class B4ExportWithoutAnalysisTests(unittest.TestCase):
    def test_fit_report_export_with_no_analysis_returns_400(self):
        saved = server.GLOBAL_ORCHESTRATOR.state
        server.GLOBAL_ORCHESTRATOR.state = {}
        try:
            status, _, data = _asgi("POST", "/api/export/pdf", body={})
        finally:
            server.GLOBAL_ORCHESTRATOR.state = saved
        self.assertEqual(status, 400)
        self.assertIn("error", data)


class B5CurriculumToggleTests(unittest.TestCase):
    SESSION = "regression-toggle-session"

    def setUp(self):
        DatabaseManager.init_db()
        # Stored plans carry no task_id; ids follow the UI scheme task_<dayIndex>_<taskIndex>.
        plan = {"days": [{"day_number": 1, "tasks": [{"title": "Read"}, {"title": "Practice"}]}]}
        DatabaseManager.save_curriculum_plan(self.SESSION, plan)

    def test_unknown_task_id_is_rejected_and_not_stored(self):
        result = DatabaseManager.toggle_curriculum_task(self.SESSION, 1, "bogus-task", True)
        self.assertFalse(result.get("success"))
        self.assertNotIn("bogus-task", result.get("checked_items", []))

    def test_known_task_id_is_stored(self):
        result = DatabaseManager.toggle_curriculum_task(self.SESSION, 1, "task_0_0", True)
        self.assertTrue(result.get("success"), result)
        self.assertIn("task_0_0", result.get("checked_items", []))

    def test_id_from_another_day_is_rejected(self):
        result = DatabaseManager.toggle_curriculum_task(self.SESSION, 2, "task_0_0", True)
        self.assertFalse(result.get("success"))

    def test_days_completed_counts_fully_checked_days(self):
        DatabaseManager.toggle_curriculum_task(self.SESSION, 1, "task_0_0", True)
        result = DatabaseManager.toggle_curriculum_task(self.SESSION, 1, "task_0_1", True)
        self.assertEqual(result.get("days_completed"), 1)
        result = DatabaseManager.toggle_curriculum_task(self.SESSION, 1, "task_0_1", False)
        self.assertEqual(result.get("days_completed"), 0)

    def test_activities_list_is_checkable(self):
        plan = {"days": [{"day_number": 1, "activities": ["Read chapter", "Solve 3 problems"]}]}
        DatabaseManager.save_curriculum_plan("regression-activities-session", plan)
        result = DatabaseManager.toggle_curriculum_task("regression-activities-session", 1, "task_0_1", True)
        self.assertTrue(result.get("success"), result)

    def test_route_reports_error_for_unknown_task(self):
        status, _, data = _asgi("POST", "/api/curriculum/toggle-task", body={
            "session_id": self.SESSION, "day_number": 1, "task_id": "bogus-task", "completed": True})
        self.assertEqual(status, 404)


class B6ToggleDayNumberTests(unittest.TestCase):
    def test_non_integer_day_number_returns_400(self):
        status, _, _ = _asgi("POST", "/api/curriculum/toggle-task", body={
            "session_id": "x", "day_number": "monday", "task_id": "t", "completed": True})
        self.assertEqual(status, 400)


class B7AllCapsSectionLineTests(unittest.TestCase):
    def test_all_caps_skill_line_stays_in_its_section(self):
        sections = split_sections(["Skills", "SQL", "Python"])
        self.assertIn("SQL", sections.get("skills", []))

    def test_unknown_all_caps_heading_still_closes_the_section(self):
        sections = split_sections(["Skills", "Python", "HOBBIES", "Chess"])
        self.assertIn("Python", sections.get("skills", []))
        self.assertNotIn("Chess", sections.get("skills", []))


class B8CompanyAliasTests(unittest.TestCase):
    def setUp(self):
        from agents.company_intel_agent import CompanyIntelAgent
        self.agent = CompanyIntelAgent()
        self.agent._synthesize_dynamic_company_intel = lambda name, domain=None: {"canonical_name": name, "synthesized": True}

    def test_bcg_is_not_mapped_to_mckinsey(self):
        intel = self.agent.get_company_intelligence("BCG Strategy Group")
        self.assertTrue(intel.get("synthesized"), intel)

    def test_consulting_word_alone_does_not_pick_a_curated_profile(self):
        intel = self.agent.get_company_intelligence("GlobalTech Consulting & Digital Solutions")
        self.assertTrue(intel.get("synthesized"), intel)

    def test_bank_word_alone_does_not_pick_goldman(self):
        intel = self.agent.get_company_intelligence("Regional Bank Holdings")
        self.assertTrue(intel.get("synthesized"), intel)

    def test_own_name_and_aliases_still_match(self):
        self.assertEqual(self.agent.get_company_intelligence("McKinsey & Company")["canonical_name"], "McKinsey & Company")
        self.assertEqual(self.agent.get_company_intelligence("AWS")["canonical_name"], "Amazon")
        self.assertEqual(self.agent.get_company_intelligence("Goldman Sachs")["canonical_name"], "Goldman Sachs")


class B9CurriculumUiTests(unittest.TestCase):
    """
    Source-level guards on the shipped UI. The suite has no browser harness, so these check the
    markup and script that the fix depends on. They do not run the page.
    """
    @classmethod
    def setUpClass(cls):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "frontend", "dist", "index.html"), encoding="utf-8") as fh:
            cls.html = fh.read()

    def test_curriculum_renderer_reads_activities(self):
        # Plans from the generator store checklist items under 'activities'.
        self.assertIn("day.tasks || day.modules || day.activities", self.html)

    def test_toggle_checks_server_response_before_reporting_success(self):
        # apiFetch resolves on HTTP 404 too, so the toggle must look at res.ok itself.
        self.assertIn("if (!res.ok)", self.html)

    def test_dead_resume_handler_is_removed(self):
        self.assertNotIn("handleResumeFileUpload", self.html)

    def test_file_pickers_do_not_offer_doc(self):
        # /api/parse/document rejects .doc with 415, so the pickers must not offer it.
        self.assertNotIn(".doc,", self.html)


if __name__ == "__main__":
    unittest.main()
