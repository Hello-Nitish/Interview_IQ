"""Exports without source text must not carry resume lines inside the profile or the verdicts."""
import json
import unittest

import tests._isolation  # noqa: F401
from utils.export_bundle import build_session_document

STATE = {"profile": {"candidate_name": "A", "evidence_lines": ["SECRET resume line"]},
         "fit_report": {"requirements_matrix": [
             {"requirement": "Python", "evidence_line": 3, "evidence_or_gap": 'Present: line 3: "SECRET resume line"'}]}}


class ExportEvidenceTests(unittest.TestCase):
    def test_source_off_means_no_resume_lines(self):
        self.assertNotIn("SECRET", json.dumps(build_session_document("s", STATE)))

    def test_source_on_keeps_them(self):
        self.assertIn("SECRET", json.dumps(build_session_document("s", STATE, include_source=True)))


if __name__ == "__main__":
    unittest.main()
