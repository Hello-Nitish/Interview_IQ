"""Tests for utils.parse_readability and its /api/parse/document readability field. Synthetic data only."""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import base64
import io
import os
import unittest

from docx import Document

from test_uat_regression import _asgi
from utils.parse_readability import analyze_parse_readability

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "parse_readability")

BASE_RESUME = [
    "Jordan Testwell",
    "jordan.testwell@example.com | +1 555 010 0199",
    "Summary",
    "Backend engineer with six years of experience.",
    "Experience",
    "Senior Backend Engineer, Acme Payments 03/2021 - Present",
    "- Reduced p95 API latency by 40 percent.",
    "Education",
    "B.Sc. Computer Science, Example State University 2014 - 2018",
    "Skills",
    "Python, SQL, Docker",
]


def _docx(paragraphs, header_text=None):
    doc = Document()
    if header_text:
        doc.sections[0].header.paragraphs[0].text = header_text
    for text in paragraphs:
        doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _ids(result):
    return {f["id"] for f in result["findings"]}


def _finding(result, fid):
    for f in result["findings"]:
        if f["id"] == fid:
            return f
    return None


def _read_fixture(name):
    with open(os.path.join(FIXTURES, name), "rb") as fh:
        return fh.read()


class FixtureTests(unittest.TestCase):
    def test_single_column_pdf_reads_cleanly(self):
        result = analyze_parse_readability(_read_fixture("jordan_single_column.pdf"), "jordan_single_column.pdf")
        self.assertTrue(result["success"])
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["band"], "reads_cleanly")
        self.assertFalse(result["layout"]["two_column"])
        self.assertEqual(result["extracted"]["name"], "Jordan Testwell")

    def test_two_column_pdf_with_sidebar_first_is_critical(self):
        result = analyze_parse_readability(_read_fixture("jordan_two_column.pdf"), "jordan_two_column.pdf")
        self.assertTrue(result["layout"]["two_column"])
        self.assertEqual(result["layout"]["column_order"], "sidebar_first")
        finding = _finding(result, "column_order")
        self.assertIsNotNone(finding)
        self.assertEqual(finding["severity"], "critical")
        self.assertEqual(result["score"], 85)
        self.assertEqual(result["band"], "minor_issues")

    def test_single_column_docx_reads_cleanly(self):
        result = analyze_parse_readability(_read_fixture("jordan_single_column.docx"), "jordan_single_column.docx")
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["band"], "reads_cleanly")

    def test_phone_ignores_year_range(self):
        result = analyze_parse_readability(_read_fixture("jordan_two_column.pdf"), "jordan_two_column.pdf")
        self.assertEqual(result["extracted"]["phones"], ["+1 555 010 0199"])


class SyntheticDocxTests(unittest.TestCase):
    def test_base_resume_is_clean(self):
        result = analyze_parse_readability(_docx(BASE_RESUME), "base.docx")
        self.assertEqual(result["score"], 100, result["findings"])

    def test_merged_name_is_critical(self):
        paras = ["JORDANTESTWELL"] + BASE_RESUME[1:]
        result = analyze_parse_readability(_docx(paras), "merged.docx")
        self.assertIn("name_merged", _ids(result))
        self.assertNotIn("name_not_found", _ids(result))
        self.assertEqual(_finding(result, "name_merged")["severity"], "critical")

    def test_name_not_found_when_top_lines_are_not_a_name(self):
        paras = ["resume 2026 draft", "contact by email only"] + BASE_RESUME[2:]
        result = analyze_parse_readability(_docx(paras), "noname.docx")
        self.assertIn("name_not_found", _ids(result))

    def test_contact_missing_when_no_email_or_phone(self):
        paras = [p for p in BASE_RESUME if "@" not in p and "555" not in p]
        result = analyze_parse_readability(_docx(paras), "nocontact.docx")
        self.assertIn("contact_missing", _ids(result))
        self.assertNotIn("contact_in_header_footer", _ids(result))

    def test_contact_in_header_is_flagged(self):
        paras = [p for p in BASE_RESUME if "@" not in p and "555" not in p]
        result = analyze_parse_readability(
            _docx(paras, header_text="jordan.testwell@example.com | +1 555 010 0199"), "header.docx")
        self.assertIn("contact_in_header_footer", _ids(result))
        self.assertNotIn("contact_missing", _ids(result))

    def test_missing_headings_lists_absent_sections(self):
        paras = ["Jordan Testwell", "jordan.testwell@example.com", "Summary", "Backend engineer."]
        result = analyze_parse_readability(_docx(paras), "noheadings.docx")
        finding = _finding(result, "missing_headings")
        self.assertIsNotNone(finding)
        self.assertIn("experience", finding["detail"])
        self.assertIn("education", finding["detail"])
        self.assertIn("skills", finding["detail"])

    def test_year_only_range_is_ambiguous_date(self):
        paras = BASE_RESUME[:5] + ["Acme Payments 2019 - 2021", "- Built billing jobs."] + BASE_RESUME[7:]
        result = analyze_parse_readability(_docx(paras), "dates.docx")
        self.assertIn("ambiguous_dates", _ids(result))

    def test_icon_glyph_is_warning(self):
        paras = BASE_RESUME[:6] + [" Reduced p95 API latency by 40 percent."] + BASE_RESUME[7:]
        result = analyze_parse_readability(_docx(paras), "icons.docx")
        self.assertIn("icon_glyphs", _ids(result))
        self.assertEqual(_finding(result, "icon_glyphs")["severity"], "warning")

    def test_glued_dash_and_smart_quotes_are_info(self):
        paras = BASE_RESUME[:6] + ["Acme–Globex project “billing”, 2019"] + BASE_RESUME[7:]
        result = analyze_parse_readability(_docx(paras), "info.docx")
        ids = _ids(result)
        self.assertIn("dash_separators", ids)
        self.assertIn("smart_quotes", ids)
        self.assertEqual(_finding(result, "dash_separators")["severity"], "info")
        self.assertEqual(_finding(result, "smart_quotes")["severity"], "info")
        self.assertEqual(result["score"], 98)

    def test_banding_fix_first_below_threshold(self):
        # name_not_found (15) + contact_missing (5) + missing_headings (5) + icon_glyphs (5) = 30 points off.
        paras = ["resume 2026 draft", "contact by email only", "Summary", "Backend  engineer."]
        result = analyze_parse_readability(_docx(paras), "fixfirst.docx")
        self.assertLess(result["score"], 75)
        self.assertEqual(result["band"], "fix_first")

    def test_score_never_negative(self):
        paras = ["x"]
        result = analyze_parse_readability(_docx(paras), "tiny.docx")
        self.assertGreaterEqual(result["score"], 0)


class ParseEndpointTests(unittest.TestCase):
    """The parse endpoint returns the readability result next to the extracted text."""

    def test_docx_response_carries_readability_without_duplicate_text(self):
        payload = base64.b64encode(_read_fixture("jordan_single_column.docx")).decode("ascii")
        status, _, data = _asgi("POST", "/api/parse/document",
                                body={"filename": "jordan_single_column.docx",
                                      "file_base64": payload, "doc_type": "resume"})
        self.assertEqual(status, 200)
        self.assertIn("Jordan Testwell", data["text"])
        readability = data["readability"]
        self.assertEqual(readability["score"], 100)
        self.assertEqual(readability["band"], "reads_cleanly")
        self.assertNotIn("extracted", readability)

    def test_two_column_pdf_response_flags_column_order(self):
        payload = base64.b64encode(_read_fixture("jordan_two_column.pdf")).decode("ascii")
        status, _, data = _asgi("POST", "/api/parse/document",
                                body={"filename": "jordan_two_column.pdf",
                                      "file_base64": payload, "doc_type": "resume"})
        self.assertEqual(status, 200)
        self.assertEqual(data["readability"]["band"], "minor_issues")
        ids = {f["id"] for f in data["readability"]["findings"]}
        self.assertIn("column_order", ids)


class EdgeTests(unittest.TestCase):
    def test_empty_payload_fails_cleanly(self):
        result = analyze_parse_readability(b"", "empty.pdf")
        self.assertFalse(result["success"])

    def test_blank_pdf_reports_no_text_layer(self):
        try:
            from reportlab.pdfgen import canvas
        except ImportError:
            self.skipTest("reportlab not installed")
        buf = io.BytesIO()
        c = canvas.Canvas(buf)
        c.showPage()
        c.save()
        result = analyze_parse_readability(buf.getvalue(), "blank.pdf")
        self.assertIn("no_text_layer", _ids(result))
        self.assertEqual(_finding(result, "no_text_layer")["severity"], "critical")


if __name__ == "__main__":
    unittest.main()
