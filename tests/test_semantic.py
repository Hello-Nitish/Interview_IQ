"""A meaning match only asks the reader to look; it never turns into a met requirement."""
import unittest
from unittest import mock

import tests._isolation  # noqa: F401
from agents.fit_analyzer import FitAnalyzerAgent
from utils import semantic

RESUME = {"evidence_lines": ["Experience", "- Led a team of six"], "technical_skills": []}
JD = {"mandatory_skills": [{"requirement": "People management"}]}


def fit():
    return FitAnalyzerAgent.__new__(FitAnalyzerAgent)._generate_failsafe_fit(RESUME, JD)


class SemanticTests(unittest.TestCase):
    def test_without_a_model_nothing_changes(self):
        self.assertFalse(semantic.available())
        self.assertEqual(fit()["requirements_matrix"][0]["verdict"], "Not shown")

    def test_a_close_line_is_offered_and_the_score_stays(self):
        with mock.patch.object(semantic, "available", return_value=True), \
                mock.patch.object(semantic, "best_line", return_value=(0, 0.9)):
            out = fit()
        row = out["requirements_matrix"][0]
        self.assertEqual((row["verdict"], row["status"]), ("Check by hand", "Missing"))
        self.assertIn("line 2", row["evidence_or_gap"])
        self.assertEqual(out["technical_match_pct"], 0.0)


if __name__ == "__main__":
    unittest.main()
