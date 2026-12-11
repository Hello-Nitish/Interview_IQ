"""
tests/test_parser_corpus.py
Regression tests for the rebuilt document parser (Stage 1, 2026-12-08).

Before the rebuild, on the corpus in tests/fixtures/parser_corpus:
  - two-column resumes mixed sidebar and main-column lines, so the Skills section came out empty;
  - PDFs that position words without space glyphs (LaTeX-style) kept only ~20% of words;
  - letter-spaced headings ('S U M M A R Y') hid every section;
  - scanned PDFs reported success with no text;
  - DOCX text boxes and header contact lines were not read.
These tests pin the corrected behaviour. scripts/eval_parser.py prints the full table.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import io
import json
import os
import sys
import unittest

from utils.document_parser import DocumentParser
from utils.parse_readability import analyze_parse_readability
from utils.pdf_text import _find_gutter, _merge_letter_spacing, text_quality

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.join(ROOT, "tests", "fixtures", "parser_corpus")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from eval_parser import score_file  # noqa: E402

with open(os.path.join(CORPUS, "truth.json"), encoding="utf-8") as _fh:
    TRUTH = json.load(_fh)

# Known limits, kept visible rather than hidden:
#  - tight_gaps.pdf sets the 18 pt name with a 0.07 em gap; splitting that would also split kerned
#    words, so the name reads as one word.
#  - OCR can misread a skill; the scanned page must still yield most of them.
NAME_EXEMPT = {"tight_gaps.pdf"}
SKILL_FLOOR = {"scanned_image.pdf": 0.6}


def _parse(filename):
    with open(os.path.join(CORPUS, filename), "rb") as fh:
        return DocumentParser.extract_text_from_bytes(fh.read(), filename)


class CorpusScoreTests(unittest.TestCase):
    def test_every_corpus_file_meets_its_targets(self):
        from utils.ocr import ocr_available
        for filename, truth in TRUTH.items():
            if truth.get("ocr") and not ocr_available():
                continue
            with self.subTest(file=filename):
                row = score_file(DocumentParser, os.path.join(CORPUS, filename), truth)
                self.assertTrue(row["read"], row)
                if truth.get("no_text"):
                    continue
                self.assertGreaterEqual(row["words"], 0.98, row)
                self.assertEqual(row.get("mixed", 0), 0, row)
                self.assertEqual(row["sections"], 1.0, row)
                self.assertGreaterEqual(row["skills"], SKILL_FLOOR.get(filename, 1.0), row)
                self.assertTrue(row["contact"], row)
                if truth.get("name") and filename not in NAME_EXEMPT:
                    self.assertTrue(row["name"], row)


class TwoColumnTests(unittest.TestCase):
    def test_sidebar_skills_stay_together_and_detected_as_two_columns(self):
        result = _parse("two_column_sidebar_left.pdf")
        lines = result["text"].splitlines()
        start = lines.index("SKILLS")
        self.assertEqual(lines[start + 1:start + 7], TRUTH["two_column_sidebar_left.pdf"]["skills"])
        self.assertEqual(result["layout"]["two_column_pages"], 1)

    def test_full_width_header_is_read_before_the_columns(self):
        lines = _parse("two_column_header_band.pdf")["text"].splitlines()
        self.assertEqual(lines[0], "Priya Sharma")
        self.assertIn("priya.sharma@example.com", lines[1])

    def test_right_aligned_dates_are_not_a_second_column(self):
        result = _parse("single_column_right_dates.pdf")
        self.assertEqual(result["layout"]["two_column_pages"], 0)
        self.assertIn("Senior Data Analyst, Flipkart Jan 2021 - Present", result["text"])


class SpacingTests(unittest.TestCase):
    def test_words_positioned_without_space_glyphs_are_split(self):
        text = _parse("space_width_gaps.pdf")["text"]
        self.assertIn("Built a demand forecasting model that cut stockouts by 18%.", text)

    def test_letter_spaced_headings_are_rejoined(self):
        lines = _parse("letter_spaced_headings.pdf")["text"].splitlines()
        for heading in ("SUMMARY", "EXPERIENCE", "SKILLS", "EDUCATION"):
            self.assertIn(heading, lines)

    def test_letter_spacing_merge_keeps_word_breaks(self):
        def w(ch, x):
            return {"text": ch, "x0": x, "x1": x + 6, "top": 0, "bottom": 10, "size": 10}
        letters = [w("W", 0), w("O", 10), w("R", 20), w("K", 30), w("A", 52), w("T", 62)]
        self.assertEqual([x["text"] for x in _merge_letter_spacing(letters)], ["WORK", "AT"])

    def test_two_single_letters_are_left_alone(self):
        def w(t, x):
            return {"text": t, "x0": x, "x1": x + 6 * len(t), "top": 0, "bottom": 10, "size": 10}
        words = [w("built", 0), w("a", 40), w("model", 50)]
        self.assertEqual([x["text"] for x in _merge_letter_spacing(words)], ["built", "a", "model"])


class GutterTests(unittest.TestCase):
    def test_band_holding_only_dates_is_not_a_column(self):
        words = []
        for row in range(10):
            words.append({"text": "Engineer", "x0": 50, "x1": 120, "top": row * 20, "bottom": row * 20 + 10})
            words.append({"text": "2021", "x0": 500, "x1": 530, "top": row * 20, "bottom": row * 20 + 10})
        self.assertIsNone(_find_gutter(words, 595))


class QualityScoreTests(unittest.TestCase):
    def test_clean_text_scores_high(self):
        self.assertGreater(text_quality("Built a demand forecasting model that cut stockouts by 18%."), 0.9)

    def test_glued_and_letter_spaced_text_score_low(self):
        self.assertLess(text_quality("Builtademandforecastingmodelthatcutstockouts by18%."), 0.5)
        self.assertLess(text_quality("S U M M A R Y and E X P E R I E N C E"), 0.5)

    def test_empty_text_scores_zero(self):
        self.assertEqual(text_quality(""), 0.0)


class NormalizationTests(unittest.TestCase):
    def test_glyph_cleanup(self):
        text = _parse("glyphs_ligatures.pdf")["text"]
        self.assertIn("- Certified Scrum Master; led efficient \"data-first\" reviews", text)
        self.assertIn("forecasting accuracy by 12%", text)       # word split across lines rejoined
        self.assertIn("stakeholder", text)                         # soft hyphen removed
        self.assertIn("Python | SQL | Power BI | Tableau", text)   # dot separators become pipes

    def test_counts_describe_the_original_file(self):
        stats = _parse("glyphs_ligatures.pdf")["normalization"]
        self.assertEqual(stats["smart_quotes"], 2)
        self.assertGreaterEqual(stats["bullets"], 3)

    def test_real_hyphenated_compound_on_one_line_is_kept(self):
        clean, _ = DocumentParser._normalize_with_stats("led data-first reviews")
        self.assertEqual(clean, "led data-first reviews")

    def test_private_use_icon_glyph_is_removed_and_counted(self):
        clean, stats = DocumentParser._normalize_with_stats(" +91 98765 43210")
        self.assertEqual(clean, "+91 98765 43210")
        self.assertEqual(stats["icon_glyphs"], 1)


class PagesAndFailureTests(unittest.TestCase):
    def test_running_header_kept_once_and_page_numbers_dropped(self):
        text = _parse("table_header_footer.pdf")["text"]
        self.assertEqual(text.count("priya.sharma@example.com"), 1)
        self.assertNotIn("Page 1 of 2", text)
        self.assertNotIn("Page 2 of 2", text)
        self.assertIn("Python | SQL | Power BI", text)

    def test_blank_pdf_fails_cleanly(self):
        result = _parse("blank_page.pdf")
        self.assertFalse(result["success"])
        self.assertTrue(result["no_text"])
        self.assertIn("No readable text", result["error"])

    def test_legacy_doc_is_rejected_with_a_clear_message(self):
        result = DocumentParser.extract_text_from_bytes(b"\xd0\xcf\x11\xe0 binary", "resume.doc")
        self.assertFalse(result["success"])
        self.assertIn(".docx", result["error"])

    def test_password_protected_pdf_is_reported(self):
        from reportlab.pdfgen import canvas
        buf = io.BytesIO()
        c = canvas.Canvas(buf, encrypt="secret")
        c.drawString(50, 750, "Priya Sharma")
        c.save()
        result = DocumentParser.extract_text_from_bytes(buf.getvalue(), "locked.pdf")
        self.assertFalse(result["success"])
        self.assertIn("password", result["error"].lower())

    def test_scanned_pdf_without_ocr_says_it_is_a_scan(self):
        from unittest import mock
        with mock.patch("utils.ocr.ocr_available", return_value=False):
            result = _parse("scanned_image.pdf")
        self.assertFalse(result["success"])
        self.assertIn("scanned image", result["error"])

    def test_scanned_pdf_is_read_with_ocr_when_installed(self):
        from utils.ocr import ocr_available
        if not ocr_available():
            self.skipTest("OCR extra not installed")
        result = _parse("scanned_image.pdf")
        self.assertTrue(result["success"])
        self.assertTrue(result["layout"]["ocr_used"])
        self.assertIn("EXPERIENCE", result["text"])
        self.assertTrue(any("OCR" in w for w in result["warnings"]))

    def test_ocr_read_scan_is_still_a_critical_readability_finding(self):
        # Most ATS do not run OCR, so a scan must not score "reads cleanly" just because we read it.
        from utils.ocr import ocr_available
        if not ocr_available():
            self.skipTest("OCR extra not installed")
        with open(os.path.join(CORPUS, "scanned_image.pdf"), "rb") as fh:
            data = fh.read()
        result = analyze_parse_readability(data, "scanned_image.pdf")
        finding = next(f for f in result["findings"] if f["id"] == "no_text_layer")
        self.assertEqual(finding["severity"], "critical")
        self.assertIn("OCR", finding["detail"])


class DocxTests(unittest.TestCase):
    def test_text_box_content_is_read_once(self):
        text = _parse("textboxes.docx")["text"]
        self.assertEqual(text.count("priya.sharma@example.com"), 1)  # VML fallback copy skipped
        self.assertEqual(text.count("Kubernetes"), 2)                 # sidebar skill + experience bullet

    def test_header_contact_is_read_and_list_bullets_marked(self):
        result = _parse("header_contact_table.docx")
        self.assertTrue(result["text"].startswith("priya.sharma@example.com | +91 98765 43210"))
        self.assertIn("- Built a demand forecasting model", result["text"])

    def test_readability_still_flags_contact_only_in_the_header(self):
        with open(os.path.join(CORPUS, "header_contact_table.docx"), "rb") as fh:
            data = fh.read()
        result = analyze_parse_readability(data, "header_contact_table.docx")
        self.assertIn("contact_in_header_footer", {f["id"] for f in result["findings"]})
        self.assertIn("priya.sharma@example.com", result["extracted"]["emails"])


class SinglePassTests(unittest.TestCase):
    def test_readability_reuses_a_given_extraction(self):
        from unittest import mock
        with open(os.path.join(CORPUS, "two_column_sidebar_left.pdf"), "rb") as fh:
            data = fh.read()
        parsed = DocumentParser.extract_text_from_bytes(data, "cv.pdf")
        with mock.patch.object(DocumentParser, "extract_text_from_bytes", side_effect=AssertionError("parsed twice")):
            result = analyze_parse_readability(data, "cv.pdf", extracted=parsed)
        self.assertTrue(result["success"])


if __name__ == "__main__":
    unittest.main()
