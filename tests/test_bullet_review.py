"""
tests/test_bullet_review.py
Phase C (2026-12-09): deterministic bullet checks, the evidence guard on rewrites, gap probes,
and the /api/analysis/bullet-review route.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import os
import unittest

from sidecar import server
from test_uat_regression import _asgi
from utils.bullet_review import check_bullet, extract_bullets, guard_rewrite, review_bullets

RESUME = """Priya Sharma
priya@example.com
Experience
Senior Data Analyst, Flipkart  Jan 2021 - Present
- Responsible for weekly reporting for the merchandising team
- Built a demand forecasting model that cut stockouts by 18%.
- Worked on the data warehouse
- Reports were prepared by me
Education
MBA, IIM Bangalore, 2021
"""


def ids(text):
    return {f["id"] for f in check_bullet(text)}


class ExtractionTests(unittest.TestCase):
    def test_only_experience_bullets_are_reviewed(self):
        bullets = extract_bullets(RESUME)
        self.assertEqual(len(bullets), 4)
        self.assertNotIn("Senior Data Analyst, Flipkart  Jan 2021 - Present", bullets)
        self.assertTrue(all("IIM" not in b for b in bullets))


class CheckTests(unittest.TestCase):
    def test_strong_bullet_with_a_result_passes(self):
        self.assertEqual(ids("Built a demand forecasting model that cut stockouts by 18%."), set())

    def test_duty_phrasing_and_missing_metric(self):
        self.assertEqual(ids("Responsible for weekly reporting for the merchandising team"),
                         {"duty_phrasing", "no_metric"})

    def test_weak_opener(self):
        self.assertIn("weak_verb", ids("Worked on the data warehouse for the finance org"))

    def test_passive_voice(self):
        self.assertIn("passive", ids("Reports were prepared by me for leadership every week"))

    def test_length_limits(self):
        self.assertIn("too_short", ids("Built dashboards"))
        self.assertIn("too_long", ids("Built " + "very " * 40 + "long bullet with 3 numbers"))


class GuardTests(unittest.TestCase):
    def test_faithful_rewrite_passes(self):
        self.assertIsNone(guard_rewrite("Worked on the billing service for the payments team",
                                        "Rebuilt the billing service for the payments team"))

    def test_invented_figure_is_rejected(self):
        self.assertIn("figures", guard_rewrite("Worked on the billing service", "Rebuilt billing, cutting costs 30%"))

    def test_invented_company_or_tool_is_rejected(self):
        self.assertIn("Stripe", guard_rewrite("Worked on the billing service", "Rebuilt the billing service at Stripe"))
        self.assertIn("Kubernetes", guard_rewrite("Worked on the billing service", "Moved the billing service to Kubernetes"))

    def test_existing_figure_may_be_kept(self):
        self.assertIsNone(guard_rewrite("Cut stockouts by 18% with a forecasting model",
                                        "Reduced stockouts by 18% with a forecasting model"))


class RewriterTests(unittest.TestCase):
    def test_rewrites_are_guarded_and_must_cite_a_real_bullet(self):
        def fake_llm(flagged):
            return [
                {"index": flagged[0]["index"], "rewrite": "Owned weekly reporting for the merchandising team"},
                {"index": flagged[1]["index"], "rewrite": "Rebuilt the data warehouse, saving 40 hours a month"},
                {"index": 99, "rewrite": "Text for a bullet that does not exist"},
            ]
        report = review_bullets(RESUME, rewriter=fake_llm)
        self.assertEqual(report["rewrite_mode"], "llm")
        rows = report["bullets"]
        self.assertEqual(rows[0]["rewrite"], "Owned weekly reporting for the merchandising team")
        warehouse = next(r for r in rows if "warehouse" in r["text"])
        self.assertNotIn("rewrite", warehouse)
        self.assertIn("40", warehouse["rewrite_rejected"])
        self.assertFalse(any("does not exist" in str(r) for r in rows))

    def test_rewriter_failure_falls_back_to_offline(self):
        def broken(_):
            raise RuntimeError("quota exceeded")
        report = review_bullets(RESUME, rewriter=broken)
        self.assertEqual(report["rewrite_mode"], "offline")
        self.assertIn("quota", report["rewrite_error"])
        self.assertTrue(report["bullets"][0]["findings"])


class ProbeAndRouteTests(unittest.TestCase):
    def setUp(self):
        server.EXPECTED_BEARER_TOKEN = None
        self._key = server.GLOBAL_ORCHESTRATOR.api_key
        server.GLOBAL_ORCHESTRATOR.api_key = None  # offline: no Gemini call in tests

    def tearDown(self):
        server.GLOBAL_ORCHESTRATOR.api_key = self._key

    def test_route_returns_checks_and_gap_probes(self):
        status, _, data = _asgi("POST", "/api/analysis/bullet-review", body={
            "resume_text": RESUME,
            "jd_text": "Mandatory:\n- Hands-on proficiency with Docker, Kubernetes and SQL\n"})
        self.assertEqual(status, 200)
        self.assertEqual(data["rewrite_mode"], "offline")
        self.assertEqual(data["summary"]["bullets"], 4)
        self.assertTrue(any("Docker" in p["probe"] for p in data["probes"]))

    def test_route_requires_resume_text(self):
        status, _, data = _asgi("POST", "/api/analysis/bullet-review", body={"jd_text": "x"})
        self.assertEqual(status, 400)

    def test_ui_has_the_panel_and_builds_it_without_html_sinks(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "frontend", "dist", "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn('id="bulletReviewPanel"', html)
        body = html.split("function renderBulletReview()", 1)[1].split("function renderKeywordCoverage()", 1)[0]
        self.assertNotIn("innerHTML", body)


if __name__ == "__main__":
    unittest.main()
