"""HTML, RTF and ODT uploads."""
import io
import unittest
import zipfile

import tests._isolation  # noqa: F401
from utils.document_parser import DocumentParser

NS = 'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" ' \
     'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'


def odt(body: str, prolog: str = "") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("content.xml", f"{prolog}<office:document-content {NS}>{body}</office:document-content>")
    return buf.getvalue()


def read(data: bytes, name: str) -> dict:
    return DocumentParser.extract_text_from_bytes(data, filename=name)


class MarkupTests(unittest.TestCase):
    def test_html_drops_scripts(self):
        out = read(b"<html><head><title>x</title></head><body><h1>Asha Rao</h1><ul><li>Python</li></ul>"
                   b"<script>alert(1)</script></body></html>", "a.html")
        self.assertIn("Asha Rao", out["text"])
        self.assertIn("Python", out["text"])
        self.assertNotIn("alert", out["text"])

    def test_rtf_keeps_text_and_accents(self):
        out = read(rb"{\rtf1\ansi{\fonttbl{\f0 Arial;}}Jos\'e9 Rao\par Python\par}", "a.rtf")
        self.assertIn("Jos\u00e9 Rao", out["text"])
        self.assertNotIn("Arial", out["text"])

    def test_odt_paragraphs(self):
        out = read(odt("<text:p>Asha Rao</text:p><text:p>Python</text:p>"), "a.odt")
        self.assertIn("Asha Rao\nPython", out["text"])

    def test_bad_files_are_refused(self):
        self.assertFalse(read(b"not rtf", "a.rtf")["success"])
        self.assertFalse(read(b"not a zip", "a.odt")["success"])
        self.assertFalse(read(odt("<text:p>x</text:p>", '<!DOCTYPE x [<!ENTITY a "b">]>'), "a.odt")["success"])


if __name__ == "__main__":
    unittest.main()
