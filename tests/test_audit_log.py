"""
tests/test_audit_log.py
Security audit log (readiness item S10, added 2026-12-08): auth failures and API key validation
are recorded with metadata only, never the token, the key or candidate text.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import json
import os
import unittest
from unittest import mock

from sidecar import server
from test_uat_regression import _asgi
from utils import audit_log
from utils.audit_log import audit, audit_log_path


def _raw():
    with open(audit_log_path(), encoding="utf-8") as fh:
        return fh.read()


def _records():
    path = audit_log_path()
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


class AuditLogTests(unittest.TestCase):
    def setUp(self):
        path = audit_log_path()
        if os.path.exists(path):
            os.remove(path)

    def tearDown(self):
        server.EXPECTED_BEARER_TOKEN = None

    def test_log_lives_next_to_the_test_database_not_in_user_data(self):
        self.assertEqual(os.path.dirname(audit_log_path()), os.path.dirname(os.environ["INTERVIEWIQ_DB_PATH"]))

    def test_missing_and_wrong_tokens_are_recorded_without_the_token(self):
        server.EXPECTED_BEARER_TOKEN = "secret-token-123"
        _asgi("GET", "/api/sessions")
        _asgi("GET", "/api/sessions", headers=[("Authorization", "Bearer wrong-token-456")])
        events = [r for r in _records() if r["event"] == "auth_failure"]
        self.assertEqual([e["reason"] for e in events], ["missing_token", "invalid_token"])
        self.assertEqual(events[0]["path"], "/api/sessions")
        raw = _raw()
        self.assertNotIn("secret-token-123", raw)
        self.assertNotIn("wrong-token-456", raw)

    def test_key_validation_records_the_result_not_the_key(self):
        with mock.patch.object(server.APIQuotaManager, "validate_api_key", return_value=(False, "bad key")):
            _asgi("POST", "/api/auth/validate-key", body={"api_key": "AIzaSyTESTKEY000", "consent": True})
        events = [r for r in _records() if r["event"] == "api_key_validated"]
        self.assertEqual(events[-1]["valid"], False)
        self.assertNotIn("AIzaSyTESTKEY000", _raw())

    def test_long_values_are_truncated_and_failures_never_raise(self):
        audit("probe", detail="x" * 5000)
        self.assertEqual(len(_records()[-1]["detail"]), audit_log.MAX_FIELD_CHARS)
        with mock.patch("utils.audit_log.open", side_effect=OSError("disk full"), create=True):
            audit("probe_failure")  # must not raise


if __name__ == "__main__":
    unittest.main()
