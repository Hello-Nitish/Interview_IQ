"""Faults found by the API audit: shared sessions, foreign callers, leftover personal data,
bad types answering 500, PDF export of long or non-Latin text, webhook and redaction errors."""
import asyncio
import io
import json
import unittest

import tests._isolation  # noqa: F401
from sidecar import server
from utils import data_retention, webhook
from utils.database import DatabaseManager
from utils.export_bundle import redact
from utils.gemini_cache import GeminiCache
from utils.pdf_exporter import PDFDossierExporter

LOCAL = [(b"host", b"127.0.0.1:8000"), (b"content-type", b"application/json")]


def call(method, path, body=None, headers=None):
    raw = json.dumps(body).encode() if body is not None else b""
    sent = []

    async def receive():
        return {"type": "http.request", "body": raw, "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": method, "path": path, "raw_path": path.encode(), "root_path": "",
             "scheme": "http", "query_string": b"", "headers": headers or LOCAL,
             "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8000)}
    asyncio.run(server.app(scope, receive, send))
    return sent[0]["status"], b"".join(m.get("body", b"") for m in sent[1:])


RESUME = "{}\nPython developer\nSkills: Python, SQL\n"
JD = "Backend Engineer\nRequirements:\n- Python\n- SQL\n"


class SessionTests(unittest.TestCase):
    def test_each_candidate_gets_a_new_session(self):
        ids = []
        for name in ("Alice Roy", "Bob Sen"):
            status, raw = call("POST", "/api/pipeline/onboard",
                               {"resume_text": RESUME.format(name), "jd_text": JD})
            self.assertEqual(status, 200)
            ids.append(json.loads(raw)["session_id"])
            server.GLOBAL_ORCHESTRATOR.state.setdefault("test_results", {"percentage": 90})
        self.assertNotEqual(ids[0], ids[1])
        self.assertNotIn("Alice", json.dumps(DatabaseManager.load_session_state(ids[1])))

    def test_a_scored_exam_shows_on_the_saved_session(self):
        _, raw = call("POST", "/api/pipeline/onboard", {"resume_text": RESUME.format("Cara Das"), "jd_text": JD})
        session_id = json.loads(raw)["session_id"]
        question = {"question_id": 1, "correct_option": "A", "topic": "Python"}
        call("POST", "/api/pipeline/score-test", {"test_questions": [question], "user_answers": {"1": "A"}})
        row = next(s for s in DatabaseManager.list_sessions() if s["session_id"] == session_id)
        self.assertEqual(row["latest_percentage"], 100.0)


class CallerTests(unittest.TestCase):
    def test_other_host_names_and_origins_are_refused(self):
        self.assertEqual(call("GET", "/", headers=[(b"host", b"attacker.example:8000")])[0], 403)
        foreign = [(b"host", b"127.0.0.1:8000"), (b"origin", b"https://attacker.example")]
        self.assertEqual(call("POST", "/api/data/delete-all", {"confirm": "DELETE ALL"}, foreign)[0], 403)
        shell = [(b"host", b"127.0.0.1:8000"), (b"origin", b"http://wails.localhost")]
        self.assertEqual(call("GET", "/api/telemetry", headers=shell)[0], 200)


class BadTypeTests(unittest.TestCase):
    CASES = (
        ("/api/pipeline/fit-analysis", {"profile": "abc", "jd_analysis": "x"}),
        ("/api/pipeline/onboard", {"resume_text": 5, "jd_text": "x"}),
        ("/api/semantic/similarity", {"query": 5, "candidates": [1]}),
        ("/api/parse/document", {"filename": 5, "file_base64": "aGk="}),
        ("/api/curriculum/toggle-task", {"session_id": ["a"]}),
        ("/api/curriculum/toggle-task", {"day_number": float("inf")}),
        ("/api/settings/retention", {"days": float("inf")}),
        ("/api/export/pdf", {"fit_report": "text"}),
        ("/api/export/pdf", {"fit_report": {"technical_match_pct": "high"}}),
    )

    def test_wrong_types_are_refused_not_crashed_on(self):
        server.GLOBAL_ORCHESTRATOR.state = {}
        for path, body in self.CASES:
            with self.subTest(path=path, body=body):
                self.assertEqual(call("POST", path, body)[0], 400)
        self.assertEqual(server.GLOBAL_ORCHESTRATOR.state, {})  # nothing kept from a refused request


class DeleteAllTests(unittest.TestCase):
    def test_no_name_email_or_cached_reply_survives(self):
        user = DatabaseManager.get_or_create_user("Zed Quill", "zed.quill@example.com")
        DatabaseManager.create_session(user, "Zed Quill")
        GeminiCache.put("key-zed", "model", False, "about Zed Quill")
        data_retention.delete_all()
        self.assertEqual(DatabaseManager.list_users(), [])
        self.assertIsNone(GeminiCache.get("key-zed"))
        with open(DatabaseManager.DB_PATH, "rb") as fh:
            self.assertNotIn(b"zed.quill@example.com", fh.read())


class PdfTests(unittest.TestCase):
    def _text(self, pdf):
        import pypdfium2
        doc = pypdfium2.PdfDocument(io.BytesIO(pdf))
        return "".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))

    def test_very_long_cells_do_not_abort_the_export(self):
        fit = {"requirements_matrix": [{"requirement": "r " * 3000, "category": "c " * 3000,
                                        "resume_evidence": "e " * 5000, "status": "Matched"}]}
        pdf = PDFDossierExporter.generate_fit_report_pdf(fit, "n " * 4000, "Role")
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_non_latin_names_are_readable(self):
        pdf = PDFDossierExporter.generate_fit_report_pdf({"technical_match_pct": 50}, "张伟 Żółć", "Role")
        self.assertIn("张伟", self._text(pdf))


    def test_study_plan_prints_the_feedback_agent_fields(self):
        step = {"recommended_action": "Rebuild the ledger model", "time_allocation": "3 Hours"}
        pdf = PDFDossierExporter.generate_dossier_pdf({"feedback": {"targeted_study_plan_next_48h": [step]}})
        text = self._text(pdf)
        self.assertIn("Rebuild the ledger model", text)
        self.assertIn("3 Hours", text)


class WebhookAndRedactionTests(unittest.TestCase):
    def test_malformed_urls_raise_a_webhook_error(self):
        for url in ("https://[abc", "https://host.example:99999/", "https://" + "a" * 70 + ".example/"):
            with self.subTest(url=url), self.assertRaises(webhook.WebhookError):
                webhook.validate_url(url)

    def test_profile_links_go_and_year_ranges_stay(self):
        out = redact("See linkedin.com/in/jane-doe and github.com/janed. 2015-2019 2020-2024. +91 98765 43210")
        self.assertNotIn("jane", out)
        self.assertIn("2015-2019 2020-2024", out)
        self.assertNotIn("98765", out)


if __name__ == "__main__":
    unittest.main()
