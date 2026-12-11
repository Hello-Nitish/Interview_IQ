"""
tests/test_html_sinks.py
Every HTML sink in the shipped UI escapes its data (readiness item S6, 2026-12-08).

frontend/vanilla/audit-html-sinks.cjs parses the page's script with acorn and checks every
${...} in innerHTML / outerHTML / insertAdjacentHTML templates. Fixed on 2026-12-08: the uploaded
file name, exam option keys (placed in an onclick attribute), the plan's duration_hours and the
stored session score went into HTML unescaped. Requires node and `npm install` in frontend/vanilla.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VANILLA = os.path.join(ROOT, "frontend", "vanilla")
SCRIPT = os.path.join(VANILLA, "audit-html-sinks.cjs")
INDEX = os.path.join(ROOT, "frontend", "dist", "index.html")


def _available() -> bool:
    return bool(shutil.which("node")) and os.path.isdir(os.path.join(VANILLA, "node_modules", "acorn"))


@unittest.skipUnless(_available(), "node and frontend/vanilla/node_modules (npm install) are required")
class HtmlSinkAuditTests(unittest.TestCase):
    def _run(self, path):
        return subprocess.run(["node", SCRIPT, path], capture_output=True, text=True, cwd=VANILLA)

    def test_shipped_ui_has_no_unescaped_interpolation(self):
        result = self._run(INDEX)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("All interpolations are escaped or verified safe.", result.stdout)

    def test_audit_catches_an_unescaped_sink(self):
        with open(INDEX, encoding="utf-8") as fh:
            html = fh.read()
        marker = "function renderResumeReadability("
        self.assertIn(marker, html)
        bad = html.replace(marker, 'function injectedSink(q) { document.body.innerHTML = `<p>${q.question}</p>`; }\n    ' + marker, 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "index.html")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(bad)
            result = self._run(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("q.question", result.stdout)

    def test_file_name_and_option_keys_are_guarded(self):
        with open(INDEX, encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("Extracting text from ${escapeHtml(file.name)}", html)
        self.assertIn("options.filter(({ letter }) => /^[A-Z]$/.test(letter))", html)
        self.assertNotIn("idx % 3 === 0 ?", html)  # difficulty is no longer invented from the position


if __name__ == "__main__":
    unittest.main()
