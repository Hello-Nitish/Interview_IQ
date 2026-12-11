"""
tests/test_export_webhook_rubrics.py
Stage 7 (2026-12-09): export bundle, optional webhook, domain rubric packs.
These replace the Phase 29 vendor integrations and the LoRA backlog item.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import base64
import http.server
import io
import json
import os
import threading
import unittest
import zipfile

from sidecar import server
from test_audit_log import _records
from test_uat_regression import _asgi
from utils import data_retention, export_bundle, rubric_packs, webhook
from utils.audit_log import audit_log_path
from utils.database import DatabaseManager
from utils.session_manager import SessionManager

STATE = {
    "session_id": "export-one", "candidate_name": "Priya Sharma",
    "profile": {"name": "Priya Sharma", "email": "priya@example.com", "phone": "+91 98765 43210",
                "summary": "Reach me at priya@example.com or +91 98765 43210.", "technical_skills": ["Python"]},
    "jd_analysis": {"role_title": "Data Analyst"},
    "fit_report": {"technical_match_pct": 60.0},
    "resume_raw_text": "RAW RESUME TEXT priya@example.com",
    "jd_raw_text": "RAW JD TEXT",
}


def make_session(sid="export-one", state=None):
    state = dict(state or STATE, session_id=sid)
    SessionManager.save_session(sid, state)


class Base(unittest.TestCase):
    def setUp(self):
        server.EXPECTED_BEARER_TOKEN = None
        DatabaseManager.init_db()
        data_retention.delete_all()
        webhook.save_settings("")
        path = audit_log_path()
        if os.path.exists(path):
            os.remove(path)


class RedactionTests(unittest.TestCase):
    def test_contact_keys_dropped_and_strings_scrubbed(self):
        out = export_bundle.redact(STATE["profile"])
        self.assertNotIn("email", out)
        self.assertNotIn("phone", out)
        self.assertNotIn("priya@example.com", out["summary"])
        self.assertNotIn("98765", out["summary"])
        self.assertEqual(out["technical_skills"], ["Python"])

    def test_years_and_short_numbers_are_not_mistaken_for_phones(self):
        self.assertEqual(export_bundle.redact("Led 40 million rows from 2019 to 2023"), "Led 40 million rows from 2019 to 2023")


class BundleTests(Base):
    def test_zip_has_json_pdf_and_manifest_without_contact_or_source_by_default(self):
        make_session()
        data, report = export_bundle.build_bundle(["export-one", "missing"])
        self.assertEqual(report["count"], 1)
        self.assertEqual(report["skipped"][0]["reason"], "not found")
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            self.assertEqual(sorted(zf.namelist()), ["export-one.json", "export-one.pdf", "manifest.json"])
            doc = json.loads(zf.read("export-one.json"))
            self.assertEqual(doc["schema"], "interviewiq.session.v1")
            self.assertTrue(doc["contact_removed"])
            raw = zf.read("export-one.json").decode()
            self.assertNotIn("priya@example.com", raw)
            self.assertNotIn("RAW RESUME TEXT", raw)
            self.assertTrue(zf.read("export-one.pdf").startswith(b"%PDF-"))

    def test_contact_and_source_can_be_included_on_request(self):
        make_session()
        data, _ = export_bundle.build_bundle(["export-one"], redact_contact=False, include_source=True, include_pdf=False)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            raw = zf.read("export-one.json").decode()
        self.assertIn("priya@example.com", raw)
        self.assertIn("RAW RESUME TEXT", raw)

    def test_route_exports_all_sessions_by_default_and_audits(self):
        make_session("a")
        make_session("b")
        status, _, data = _asgi("POST", "/api/export/bundle", body={})
        self.assertEqual((status, data["count"]), (200, 2))
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(data["zip_base64"]))) as zf:
            self.assertIn("a.json", zf.namelist())
        self.assertEqual(_records()[-1]["event"], "bundle_exported")
        status, _, _ = _asgi("POST", "/api/export/bundle", body={"session_ids": "nope"})
        self.assertEqual(status, 400)

    def test_too_many_sessions_refused(self):
        with self.assertRaises(ValueError):
            export_bundle.build_bundle(["x"] * (export_bundle.MAX_SESSIONS + 1))


class _Receiver(http.server.BaseHTTPRequestHandler):
    received = []
    mode = "ok"

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        _Receiver.received.append({"headers": dict(self.headers), "body": body, "path": self.path})
        if _Receiver.mode == "redirect":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/elsewhere")
        else:
            self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


class WebhookTests(Base):
    @classmethod
    def setUpClass(cls):
        cls.httpd = http.server.HTTPServer(("127.0.0.1", 0), _Receiver)
        cls.url = f"http://127.0.0.1:{cls.httpd.server_address[1]}/hook"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        super().setUp()
        _Receiver.received, _Receiver.mode = [], "ok"

    def test_url_rules(self):
        for bad in ("", "ftp://example.com/x", "http://example.com/hook", "https://user:pw@localhost/x",
                    "https://169.254.169.254/latest", "https://0.0.0.0/x", "localhost"):
            with self.assertRaises(webhook.WebhookError, msg=bad):
                webhook.validate_url(bad)
        self.assertTrue(webhook.validate_url("https://localhost/hook").startswith("https://"))
        self.assertTrue(webhook.validate_url("http://127.0.0.1:8080/h").startswith("http://"))

    def test_nothing_is_sent_unless_asked_and_secret_is_never_returned(self):
        status, _, data = _asgi("POST", "/api/settings/webhook", body={"url": self.url, "secret": "s3cret-value"})
        self.assertEqual(status, 200)
        self.assertEqual((data["configured"], data["has_secret"], data["host"]), (True, True, "127.0.0.1"))
        self.assertNotIn("s3cret-value", json.dumps(data))
        _, _, again = _asgi("GET", "/api/settings/webhook")
        self.assertNotIn("s3cret-value", json.dumps(again))
        self.assertEqual(_Receiver.received, [])  # saving a webhook sends nothing

    def test_send_posts_signed_redacted_json(self):
        make_session()
        _asgi("POST", "/api/settings/webhook", body={"url": self.url, "secret": "s3cret-value"})
        status, _, data = _asgi("POST", "/api/webhook/send", body={"session_id": "export-one"})
        self.assertEqual((status, data["ok"], data["status"]), (200, True, 200))
        hit = _Receiver.received[0]
        self.assertEqual(hit["path"], "/hook")
        headers = {k.lower(): v for k, v in hit["headers"].items()}  # header names are case-insensitive
        self.assertEqual(headers["x-interviewiq-signature"], webhook.sign(hit["body"], "s3cret-value"))
        self.assertEqual(headers["x-interviewiq-event"], "session.exported")
        doc = json.loads(hit["body"])
        self.assertEqual(doc["schema"], "interviewiq.session.v1")
        self.assertNotIn(b"priya@example.com", hit["body"])
        self.assertNotIn(b"RAW RESUME", hit["body"])

    def test_audit_records_host_and_result_but_not_url_path_or_secret(self):
        make_session()
        _asgi("POST", "/api/settings/webhook", body={"url": self.url + "?token=abc", "secret": "s3cret-value"})
        _asgi("POST", "/api/webhook/send", body={"session_id": "export-one"})
        with open(audit_log_path(), encoding="utf-8") as fh:
            log = fh.read()
        sent = [r for r in _records() if r["event"] == "webhook_sent"][-1]
        self.assertEqual((sent["host"], sent["status"]), ("127.0.0.1", 200))
        for secret in ("s3cret-value", "token=abc", "/hook"):
            self.assertNotIn(secret, log)

    def test_redirects_are_not_followed(self):
        make_session()
        _Receiver.mode = "redirect"
        _asgi("POST", "/api/settings/webhook", body={"url": self.url})
        status, _, data = _asgi("POST", "/api/webhook/send", body={"session_id": "export-one"})
        self.assertEqual((data["status"], data["ok"]), (302, False))
        self.assertEqual(len(_Receiver.received), 1)

    def test_errors_for_missing_session_missing_config_and_unreachable_host(self):
        make_session()
        _asgi("POST", "/api/settings/webhook", body={"url": self.url})
        status, _, _ = _asgi("POST", "/api/webhook/send", body={"session_id": "nope"})
        self.assertEqual(status, 404)
        _asgi("POST", "/api/settings/webhook", body={"url": ""})
        status, _, data = _asgi("POST", "/api/webhook/send", body={"session_id": "export-one"})
        self.assertEqual(status, 502)
        self.assertIn("No webhook", data["error"])
        webhook.save_settings("http://127.0.0.1:1/closed")
        status, _, data = _asgi("POST", "/api/webhook/send", body={"session_id": "export-one"})
        self.assertEqual(status, 502)

    def test_invalid_url_is_rejected_by_the_route(self):
        status, _, data = _asgi("POST", "/api/settings/webhook", body={"url": "http://example.com/hook"})
        self.assertEqual(status, 400)


class RubricPackTests(unittest.TestCase):
    def test_every_pack_is_complete_and_marked_draft(self):
        packs = rubric_packs.load_packs()
        self.assertEqual({p["id"] for p in packs}, {"finance", "clinical_research", "corporate_law"})
        for p in packs:
            self.assertTrue(p["status"].startswith("draft"), p["id"])
            self.assertGreaterEqual(len(p["dimensions"]), 4)
            for d in p["dimensions"]:
                self.assertTrue(d["name"] and d["what_good_looks_like"] and len(d["probes"]) >= 2)

    def test_pack_is_suggested_only_on_clear_evidence(self):
        pack = rubric_packs.detect_pack("Mandatory: DCF valuation, financial modeling and Bloomberg experience")
        self.assertEqual(pack["id"], "finance")
        self.assertGreaterEqual(len(pack["matched_keywords"]), rubric_packs.MIN_SCORE)
        self.assertIsNone(rubric_packs.detect_pack("Python backend engineer who knows Docker and valuation"))
        self.assertEqual(rubric_packs.detect_pack("GCP monitoring visit, informed consent, CRF and EDC data management")["id"],
                         "clinical_research")

    def test_keywords_match_whole_words_only(self):
        self.assertIsNone(rubric_packs.detect_pack("dcfx valuations audits contracts portfolios"))

    def test_malformed_pack_is_reported(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "bad.json"), "w", encoding="utf-8") as fh:
                json.dump({"id": "bad"}, fh)
            with self.assertRaises(ValueError):
                rubric_packs.load_packs(tmp)

    def test_route(self):
        server.EXPECTED_BEARER_TOKEN = None
        status, _, data = _asgi("POST", "/api/analysis/rubric-pack",
                                body={"jd_text": "Due diligence, contract drafting, M&A and shareholder agreements"})
        self.assertEqual((status, data["pack"]["id"]), (200, "corporate_law"))
        status, _, data = _asgi("POST", "/api/analysis/rubric-pack", body={"jd_text": "Frontend developer"})
        self.assertIsNone(data["pack"])
        status, _, _ = _asgi("POST", "/api/analysis/rubric-pack", body={})
        self.assertEqual(status, 400)


class UiWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "frontend", "dist", "index.html"), encoding="utf-8") as fh:
            cls.html = fh.read()

    def test_controls_exist(self):
        for needle in ("exportAllSessions()", 'id="webhookUrl"', 'id="webhookSecret"', "sendWebhook()",
                       'id="rubricPanel"', "/api/analysis/rubric-pack"):
            self.assertIn(needle, self.html)

    def test_sending_asks_for_confirmation_and_names_the_host(self):
        body = self.html.split("async function sendWebhook()", 1)[1].split("// Domain rubric pack", 1)[0]
        self.assertIn("window.confirm(", body)
        self.assertIn("w.host", body)

    def test_secret_field_is_cleared_after_saving_and_panel_uses_no_innerhtml(self):
        save = self.html.split("async function saveWebhook()", 1)[1].split("async function sendWebhook()", 1)[0]
        self.assertIn('document.getElementById("webhookSecret").value = ""', save)
        panel = self.html.split("function renderRubricPanel()", 1)[1].split("async function loadRetentionStatus()", 1)[0]
        self.assertNotIn("innerHTML", panel)


if __name__ == "__main__":
    unittest.main()
