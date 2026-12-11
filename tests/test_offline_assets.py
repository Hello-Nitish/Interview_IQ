"""
tests/test_offline_assets.py
The shipped UI must render without network access (defect O6, fixed 2026-12-08).

Before: Tailwind came from the Play CDN and fonts from Google Fonts. With no internet (and in the
desktop shell when offline) the page rendered unstyled. Now the stylesheet is compiled from
frontend/vanilla and the fonts are bundled in frontend/dist/assets.
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "frontend", "dist")

# Class names that are not Tailwind utilities on purpose:
#  - JavaScript hooks with no styling;
#  - Tailwind v4 names that do not exist in v3.4 (what the CDN served), so they were no-ops before
#    the change and still are. Kept so the look does not change.
NOT_TAILWIND = {"light", "qb-card", "qb-tab", "shadow-xs", "shadow-2xs", "backdrop-blur-xs", "border-3"}


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class OfflineAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = _read("frontend", "dist", "index.html")
        cls.css = _read("frontend", "dist", "assets", "app.css")

    def test_no_cdn_or_remote_font_is_loaded(self):
        for host in ("cdn.tailwindcss.com", "fonts.googleapis.com", "fonts.gstatic.com", "unpkg.com", "jsdelivr"):
            self.assertNotIn(host, self.html)

    def test_page_links_the_compiled_stylesheet(self):
        self.assertIn('href="assets/app.css"', self.html)

    def test_every_bundled_font_referenced_by_the_css_exists(self):
        fonts = re.findall(r'url\("?(fonts/[^")]+)"?\)', self.css)
        self.assertGreaterEqual(len(fonts), 10)
        for rel in fonts:
            self.assertTrue(os.path.exists(os.path.join(DIST, "assets", rel)), rel)

    def test_stylesheet_is_not_stale(self):
        # A class added to the HTML without rebuilding (cd frontend/vanilla && npm run build) fails here.
        style_block = "\n".join(re.findall(r"<style>(.*?)</style>", self.html, re.S))
        tokens = set()
        for attr in re.findall(r'class(?:Name)?\s*=\s*["`\']([^"`\']*)["`\']', self.html):
            tokens.update(t for t in attr.split() if re.fullmatch(r"[a-z][a-z0-9-]*", t))
        missing = sorted(t for t in tokens - NOT_TAILWIND
                         if "." + t not in self.css and "." + t not in style_block)
        self.assertEqual(missing, [], "Rebuild the stylesheet: cd frontend/vanilla && npm run build")

    def test_react_build_cannot_empty_the_shipped_ui(self):
        vite = _read("frontend", "vite.config.ts")
        out_dir = re.search(r"outDir:\s*'([^']+)'", vite).group(1)
        self.assertNotEqual(out_dir.rstrip("/"), "dist")


if __name__ == "__main__":
    unittest.main()
