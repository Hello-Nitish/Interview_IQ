"""
tests/test_ocr_engines.py
OCR engine choice (2026-12-12): OCRia-nano through LiteParse first, RapidOCR second.
The engines are faked here, so these tests pass with or without either installed.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import sys
import types
import unittest
from unittest import mock

from utils import ocr


class _Item:
    def __init__(self, confidence):
        self.confidence = confidence


class _Page:
    def __init__(self, page_num, text, confidences):
        self.page_num, self.text = page_num, text
        self.text_items = [_Item(c) for c in confidences]


def _fake_liteparse(pages, seen):
    module = types.ModuleType("liteparse")

    class LiteParse:
        def __init__(self, **kwargs):
            seen.update(kwargs)

        def parse(self, data):
            return types.SimpleNamespace(pages=pages)

    module.LiteParse = LiteParse
    return module


class OcrEngineChoice(unittest.TestCase):
    def test_ocria_pages_are_mapped_by_page_number_and_asked_for_only_the_scans(self):
        seen = {}
        pages = [_Page(2, "Meera Nair", [0.99, 0.97]), _Page(3, "EDUCATION", [0.5]), _Page(9, "extra", [1.0])]
        with mock.patch.dict(sys.modules, {"liteparse": _fake_liteparse(pages, seen)}):
            out = ocr._ocria_pages(b"%PDF", [1, 2])
        self.assertEqual(seen["target_pages"], "2,3")
        self.assertEqual(seen["ocr_backend"], "ocria-nano")
        self.assertTrue(seen["quiet"])
        self.assertEqual(sorted(out), [1, 2])               # page 9 was not asked for
        self.assertEqual(out[1], {"text": "Meera Nair", "confidence": 0.98, "boxes": 2})

    def test_a_page_with_no_confidences_reports_zero_not_a_crash(self):
        with mock.patch.dict(sys.modules, {"liteparse": _fake_liteparse([_Page(1, "", [])], {})}):
            self.assertEqual(ocr._ocria_pages(b"%PDF", [0])[0], {"text": "", "confidence": 0.0, "boxes": 0})

    def test_not_ready_without_the_package_or_with_a_broken_install(self):
        with mock.patch("importlib.util.find_spec", return_value=None):
            self.assertFalse(ocr._ocria_ready())
        with mock.patch("importlib.util.find_spec", side_effect=RuntimeError("broken")):
            self.assertFalse(ocr._ocria_ready())

    def test_available_when_either_engine_is_installed(self):
        for ocria, rapid, expected in ((True, False, True), (False, True, True), (False, False, False)):
            with mock.patch.object(ocr, "_ocria_ready", return_value=ocria), \
                    mock.patch.object(ocr, "_rapidocr_installed", return_value=rapid):
                self.assertEqual(ocr.ocr_available(), expected)

    def test_ocria_failure_is_reported_when_there_is_no_second_engine(self):
        with mock.patch.object(ocr, "_ocria_ready", return_value=True), \
                mock.patch.object(ocr, "_ocria_pages", side_effect=RuntimeError("model failed")), \
                mock.patch.object(ocr, "_rapidocr_installed", return_value=False):
            with self.assertRaises(RuntimeError):
                ocr.ocr_pdf_pages(b"%PDF", [0])

    def test_ocria_result_is_used_without_touching_rapidocr(self):
        expected = {0: {"text": "ok", "confidence": 1.0, "boxes": 1}}
        with mock.patch.object(ocr, "_ocria_ready", return_value=True), \
                mock.patch.object(ocr, "_ocria_pages", return_value=expected), \
                mock.patch.object(ocr, "_get_engine", side_effect=AssertionError("RapidOCR must not load")):
            self.assertEqual(ocr.ocr_pdf_pages(b"%PDF", [0]), expected)

    def test_packaged_app_points_liteparse_at_its_own_model_folder(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "ocria", "models"))
            with mock.patch.object(sys, "frozen", True, create=True), \
                    mock.patch.object(sys, "_MEIPASS", root, create=True), \
                    mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("LITEPARSE_MODEL_DIR", None)
                ocr._use_bundled_model()
                self.assertEqual(os.environ["LITEPARSE_MODEL_DIR"], os.path.join(root, "ocria", "models"))
                os.environ["LITEPARSE_MODEL_DIR"] = "mine"      # a user's own setting wins
                ocr._use_bundled_model()
                self.assertEqual(os.environ["LITEPARSE_MODEL_DIR"], "mine")

    def test_from_source_the_model_folder_is_left_alone(self):
        import os
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LITEPARSE_MODEL_DIR", None)
            ocr._use_bundled_model()
            self.assertNotIn("LITEPARSE_MODEL_DIR", os.environ)


if __name__ == "__main__":
    unittest.main()
