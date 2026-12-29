"""Edited requirements, verdict overrides, comparison and Word export."""
import io
import json
import unittest

import tests._isolation  # noqa: F401
from tests.test_regressions_api_audit import call
from utils import review

PROFILE = {"candidate_name": "Asha", "technical_skills": ["Python"], "total_experience_years": 4.0,
           "evidence_lines": ["- Built Python services"], "work_experience": [{"role": "Dev", "achievements": ["Built x"]}]}


class ReviewTests(unittest.TestCase):
    def test_override_changes_the_score_and_keeps_the_system_verdict(self):
        items = review.clean_requirements([{"requirement": "Python"}, {"requirement": "Kubernetes", "override": "Met"}])
        fit = review.review(PROFILE, items)
        self.assertEqual(fit["technical_match_pct"], 100.0)
        self.assertEqual(fit["requirements_matrix"][1]["system_verdict"], "Not shown")

    def test_nice_to_have_does_not_count_and_years_are_checked(self):
        items = review.clean_requirements([{"requirement": "6+ years of experience"},
                                           {"requirement": "Go", "must": False}])
        self.assertEqual(review.review(PROFILE, items)["technical_match_pct"], 0.0)

    def test_bad_input_is_refused(self):
        for bad in (None, [], [{"requirement": 5}], [{"requirement": "x", "override": "Great"}]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                review.clean_requirements(bad)

    def test_compare_does_not_reorder(self):
        state = {"profile": {"candidate_name": "B"}, "fit_report": {"requirements_matrix": [
            {"requirement": "Python", "verdict": "Met"}]}}
        out = review.compare([{"profile": {"candidate_name": "A"}}, state])
        self.assertEqual([c["name"] for c in out["candidates"]], ["A", "B"])
        self.assertEqual(out["rows"][0]["verdicts"], ["Not asked", "Met"])

    def test_word_file_contains_what_was_read(self):
        from docx import Document
        doc = Document(io.BytesIO(review.resume_docx(PROFILE)))
        text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("Asha", text)
        self.assertIn("Built x", text)

    def test_routes_refuse_bad_requests(self):
        self.assertEqual(call("POST", "/api/sessions-compare", {"session_ids": ["one"]})[0], 400)
        status, raw = call("POST", "/api/analysis/review", {"requirements": "x"})
        self.assertEqual(status, 400, json.loads(raw))


class WeightTests(unittest.TestCase):
    def test_heavier_requirements_count_for_more(self):
        items = review.clean_requirements([{"requirement": "Python", "weight": 1},
                                           {"requirement": "Kubernetes", "weight": 3}])
        self.assertEqual(review.review(PROFILE, items)["technical_match_pct"], 25.0)

    def test_equal_weights_keep_the_old_score(self):
        items = review.clean_requirements([{"requirement": "Python"}, {"requirement": "Kubernetes"}])
        self.assertEqual(review.review(PROFILE, items)["technical_match_pct"], 50.0)

    def test_bad_weights_are_refused(self):
        for bad in (0, 6, 1.5, "2", True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                review.clean_requirements([{"requirement": "x", "weight": bad}])


if __name__ == "__main__":
    unittest.main()
