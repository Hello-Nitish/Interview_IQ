"""
tests/test_data_retention.py
Phase E (2026-12-09): delete a session, delete everything, retention period, Gemini consent.
All data lives in the throw-away database and sessions folder set up by tests/_isolation.py.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import json
import os
import unittest
from datetime import datetime, timedelta

from sidecar import server
from test_audit_log import _records
from test_uat_regression import _asgi
from utils import data_retention
from utils.audit_log import audit_log_path
from utils.database import DatabaseManager
from utils.session_manager import SessionManager


def _make_session(sid, age_days=0, with_plan=True):
    SessionManager.save_session(sid, {"session_id": sid, "candidate_name": "Priya", "resume_raw_text": "secret resume"})
    if with_plan:
        DatabaseManager.save_curriculum_plan(sid, {"days": [{"day_number": 1, "activities": ["a"]}]})
    stamp = (datetime.now() - timedelta(days=age_days)).isoformat()
    with DatabaseManager.get_connection() as conn:
        conn.execute("UPDATE sessions SET updated_at = ? WHERE session_id = ?", (stamp, sid))
    path = os.path.join(SessionManager.SESSIONS_DIR, sid + ".json")
    old = (datetime.now() - timedelta(days=age_days)).timestamp()
    os.utime(path, (old, old))


def _count(table):
    with DatabaseManager.get_connection() as conn:
        return conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]


class RetentionBase(unittest.TestCase):
    def setUp(self):
        server.EXPECTED_BEARER_TOKEN = None
        DatabaseManager.init_db()
        data_retention.delete_all()
        with DatabaseManager.get_connection() as conn:
            conn.execute("DELETE FROM app_settings") if conn.execute(
                "SELECT name FROM sqlite_master WHERE name='app_settings'").fetchone() else None
        path = audit_log_path()
        if os.path.exists(path):
            os.remove(path)


class DeleteSessionTests(RetentionBase):
    def test_delete_removes_rows_file_and_cascaded_tables(self):
        _make_session("keep-me")
        _make_session("drop-me")
        result = data_retention.delete_session("drop-me")
        self.assertTrue(result["deleted"])
        self.assertEqual(_count("sessions"), 1)
        self.assertEqual(_count("curriculum_plans"), 1)
        self.assertFalse(os.path.exists(os.path.join(SessionManager.SESSIONS_DIR, "drop-me.json")))
        self.assertTrue(os.path.exists(os.path.join(SessionManager.SESSIONS_DIR, "keep-me.json")))

    def test_path_like_ids_are_refused_and_touch_nothing(self):
        _make_session("keep-me")
        for bad in ("../keep-me", "..\\keep-me", "a/b", "", "x" * 200, "keep-me.json"):
            with self.assertRaises(ValueError):
                data_retention.delete_session(bad)
        self.assertEqual(_count("sessions"), 1)

    def test_route_deletes_and_reports_missing(self):
        _make_session("route-session")
        status, _, data = _asgi("DELETE", "/api/sessions/route-session")
        self.assertEqual(status, 200)
        self.assertTrue(data["database"])
        status, _, _ = _asgi("DELETE", "/api/sessions/route-session")
        self.assertEqual(status, 404)
        status, _, _ = _asgi("DELETE", "/api/sessions/bad..id")
        self.assertEqual(status, 400)

    def test_deletion_is_audited_by_id_only(self):
        _make_session("audited-session")
        data_retention.delete_session("audited-session")
        events = [r for r in _records() if r["event"] == "session_deleted"]
        self.assertEqual(events[-1]["session_id"], "audited-session")
        with open(audit_log_path(), encoding="utf-8") as fh:
            self.assertNotIn("secret resume", fh.read())

    def test_deleting_the_active_session_clears_server_state(self):
        _make_session("active-session")
        server.GLOBAL_ORCHESTRATOR.session_id = "active-session"
        server.GLOBAL_ORCHESTRATOR.state = {"resume_raw_text": "secret resume"}
        _asgi("DELETE", "/api/sessions/active-session")
        self.assertEqual(server.GLOBAL_ORCHESTRATOR.state, {})


class DeleteAllTests(RetentionBase):
    def test_delete_all_clears_sessions_files_and_cache(self):
        _make_session("one")
        _make_session("two")
        with DatabaseManager.get_connection() as conn:
            conn.execute("INSERT INTO api_response_cache(prompt_hash, model_name, is_json, response_text, created_at) "
                         "VALUES('h', 'm', 1, 'derived from resume', ?)", (datetime.now().isoformat(),))
        result = data_retention.delete_all()
        self.assertEqual((result["sessions"], result["cache_rows"], result["files"]), (2, 1, 2))
        self.assertEqual((_count("sessions"), _count("api_response_cache"), _count("curriculum_plans")), (0, 0, 0))

    def test_route_needs_the_typed_confirmation(self):
        _make_session("one")
        for body in ({}, {"confirm": "yes"}, {"confirm": "delete all"}):
            status, _, _ = _asgi("POST", "/api/data/delete-all", body=body)
            self.assertEqual(status, 400)
        self.assertEqual(_count("sessions"), 1)
        status, _, data = _asgi("POST", "/api/data/delete-all", body={"confirm": "DELETE ALL"})
        self.assertEqual((status, data["sessions"]), (200, 1))
        self.assertEqual(_records()[-1]["event"], "data_purged")


class RetentionTests(RetentionBase):
    def test_unconfigured_retention_deletes_nothing_even_for_old_data(self):
        _make_session("ancient", age_days=900)
        outcome = data_retention.run_startup_retention()
        self.assertEqual(outcome["purged"], 0)
        self.assertFalse(outcome["configured"])
        self.assertEqual(_count("sessions"), 1)

    def test_configured_retention_removes_only_old_sessions(self):
        _make_session("old", age_days=120)
        _make_session("recent", age_days=5)
        data_retention.set_retention_days(90)
        outcome = data_retention.run_startup_retention()
        self.assertEqual(outcome["purged"], 1)
        ids = [r["session_id"] for r in DatabaseManager.list_sessions()]
        self.assertEqual(ids, ["recent"])
        self.assertFalse(os.path.exists(os.path.join(SessionManager.SESSIONS_DIR, "old.json")))

    def test_zero_keeps_everything(self):
        _make_session("ancient", age_days=900)
        data_retention.set_retention_days(0)
        self.assertEqual(data_retention.run_startup_retention()["purged"], 0)
        self.assertEqual(_count("sessions"), 1)

    def test_setting_validates_range_and_route_round_trips(self):
        with self.assertRaises(ValueError):
            data_retention.set_retention_days(-1)
        with self.assertRaises(ValueError):
            data_retention.set_retention_days(100000)
        _make_session("old", age_days=200)
        status, _, data = _asgi("GET", "/api/settings/retention")
        self.assertEqual((data["days"], data["configured"], data["would_delete_now"]), (90, False, 1))
        status, _, data = _asgi("POST", "/api/settings/retention", body={"days": 30})
        self.assertEqual((status, data["days"], data["configured"]), (200, 30, True))
        status, _, _ = _asgi("POST", "/api/settings/retention", body={"days": "many"})
        self.assertEqual(status, 400)
        self.assertEqual(_count("sessions"), 1)  # saving a setting never deletes by itself


class ConsentTests(RetentionBase):
    def test_key_validation_requires_consent(self):
        status, _, data = _asgi("POST", "/api/auth/validate-key", body={"api_key": "AIzaSyTESTKEY000"})
        self.assertEqual(status, 400)
        self.assertIn("Consent required", data["message"])
        status, _, _ = _asgi("POST", "/api/auth/validate-key", body={"api_key": "AIzaSyTESTKEY000", "consent": "yes"})
        self.assertEqual(status, 400)

    def test_ui_has_notice_consent_and_delete_controls(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "frontend", "dist", "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        for needle in ('id="privacyNotice"', 'id="consentInput"', "consent: document.getElementById(\"consentInput\").checked",
                       'id="retentionDays"', "deleteAllData()", "function deleteSession(", "DELETE ALL"):
            self.assertIn(needle, html)


if __name__ == "__main__":
    unittest.main()
