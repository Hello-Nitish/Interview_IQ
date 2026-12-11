"""
tests/test_properties.py
Property tests (Phase D). Hypothesis generates many inputs and checks rules that must always hold,
instead of a few hand-picked examples. Skipped when hypothesis is not installed
(pip install -r requirements-dev.txt).
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import unittest

try:
    from hypothesis import HealthCheck, given, settings, strategies as st
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from utils.bullet_review import check_bullet, extract_bullets, guard_rewrite
from utils.document_parser import DocumentParser
from utils.heuristic_extractors import clean_lines, extract_listed_skills, split_sections
from utils.keyword_coverage import analyze_keyword_coverage
from utils.pdf_text import text_quality

if HAVE:
    SETTINGS = settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    # Mostly printable text plus the awkward characters resumes contain.
    TEXT = st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"), max_size=400)
    WORDS = st.lists(st.text(alphabet="abcdefghijklmnopqrstuvwxyzABCDEF0123456789+#.", min_size=1, max_size=12),
                     max_size=12).map(" ".join)
else:
    SETTINGS = lambda f: f  # noqa: E731
    TEXT = WORDS = None


@unittest.skipUnless(HAVE, "hypothesis not installed")
class NormalizationProperties(unittest.TestCase):
    @SETTINGS
    @given(TEXT)
    def test_cleaning_twice_equals_cleaning_once(self, text):
        once, _ = DocumentParser._normalize_with_stats(text)
        twice, _ = DocumentParser._normalize_with_stats(once)
        self.assertEqual(once, twice)

    @SETTINGS
    @given(TEXT)
    def test_cleaned_text_has_no_control_noise(self, text):
        clean, _ = DocumentParser._normalize_with_stats(text)
        for bad in ("\x00", "­", "​", "﻿", "\r"):
            self.assertNotIn(bad, clean)
        self.assertNotIn("\n\n\n", clean)
        self.assertEqual(clean, clean.strip())

    @SETTINGS
    @given(TEXT)
    def test_ascii_words_survive_cleaning(self, text):
        # Cleaning may change symbols, never drop plain words.
        import re
        clean, _ = DocumentParser._normalize_with_stats(text)
        for word in re.findall(r"[A-Za-z]{4,}", text):
            if "-" in text:  # a wrapped word may be rejoined; skip the join case
                continue
            self.assertIn(word, clean.replace("\n", " ") + " " + clean)


@unittest.skipUnless(HAVE, "hypothesis not installed")
class SectionProperties(unittest.TestCase):
    @SETTINGS
    @given(st.lists(WORDS, max_size=25))
    def test_split_sections_never_invents_lines(self, lines):
        lines = [ln for ln in lines if ln.strip()]
        sections = split_sections(lines)
        pool = set(lines)
        for content in sections.values():
            for line in content:
                self.assertIn(line, pool)

    @SETTINGS
    @given(st.lists(WORDS, max_size=25))
    def test_each_line_appears_at_most_as_often_as_it_was_given(self, lines):
        from collections import Counter
        lines = [ln for ln in lines if ln.strip()]
        given_counts = Counter(lines)
        out = Counter(line for content in split_sections(lines).values() for line in content)
        for line, n in out.items():
            self.assertLessEqual(n, given_counts[line])

    @SETTINGS
    @given(TEXT)
    def test_clean_lines_never_returns_blank_lines(self, text):
        self.assertTrue(all(ln.strip() for ln in clean_lines(text)))

    @SETTINGS
    @given(st.lists(WORDS, max_size=8))
    def test_listed_skills_are_unique_and_short(self, lines):
        skills = extract_listed_skills(lines)
        self.assertEqual(len(skills), len({s.lower() for s in skills}))
        self.assertTrue(all(1 <= len(s) <= 40 for s in skills))


@unittest.skipUnless(HAVE, "hypothesis not installed")
class ScoringProperties(unittest.TestCase):
    @SETTINGS
    @given(TEXT)
    def test_text_quality_is_between_zero_and_one(self, text):
        self.assertTrue(0.0 <= text_quality(text) <= 1.0)

    @SETTINGS
    @given(WORDS, WORDS)
    def test_keyword_coverage_is_bounded_and_consistent(self, resume, jd):
        result = analyze_keyword_coverage("Skills\n" + (resume or "x"), "Mandatory:\n- " + (jd or "y"))
        self.assertTrue(result["success"])
        for group in (result["mandatory"], result["preferred"]):
            self.assertLessEqual(group["units_found"], group["units_total"])
            pct = group["coverage_pct"]
            self.assertTrue(pct is None or 0.0 <= pct <= 100.0)
            self.assertEqual(group["found"] + group["partial"] + group["missing"] + group["not_scored"],
                             len(group["keywords"]))

    @SETTINGS
    @given(WORDS)
    def test_a_requirement_that_is_in_the_resume_is_never_missing(self, phrase):
        # If the exact phrase is a resume line, the requirement cannot be reported missing.
        if not any(c.isalpha() for c in phrase):
            return
        result = analyze_keyword_coverage("Skills\n" + phrase, "Mandatory:\n- " + phrase)
        for row in result["mandatory"]["keywords"]:
            self.assertNotEqual(row["status"], "missing", row)


@unittest.skipUnless(HAVE, "hypothesis not installed")
class BulletProperties(unittest.TestCase):
    @SETTINGS
    @given(TEXT)
    def test_checks_never_crash_and_always_carry_a_suggestion(self, text):
        for finding in check_bullet(text):
            self.assertTrue(finding["suggestion"])

    @SETTINGS
    @given(WORDS)
    def test_a_rewrite_identical_to_the_source_always_passes_the_guard(self, text):
        if text.strip():
            self.assertIsNone(guard_rewrite(text, text))

    @SETTINGS
    @given(WORDS, st.integers(min_value=0, max_value=10**6))
    def test_adding_a_new_number_is_always_rejected(self, text, n):
        if not text.strip() or str(n) in text:
            return
        self.assertIsNotNone(guard_rewrite(text, f"{text} {n}"))

    @SETTINGS
    @given(TEXT)
    def test_extracted_bullets_come_from_the_resume(self, text):
        lines = set(clean_lines(text))
        for bullet in extract_bullets("Experience\n" + text):
            self.assertTrue(any(bullet in ln for ln in lines | {"Experience"}))


@unittest.skipUnless(HAVE, "hypothesis not installed")
class ChecklistProperties(unittest.TestCase):
    @SETTINGS
    @given(st.lists(st.lists(st.integers(0, 3), max_size=3), max_size=6), st.integers(-2, 9), st.integers(-2, 9))
    def test_toggle_ids_are_valid_only_for_their_own_day(self, tasks_per_day, day, task):
        from utils.database import DatabaseManager
        days = [{"activities": ["x"] * len(t)} for t in tasks_per_day]
        by_day = DatabaseManager._curriculum_task_ids(days)
        wanted = f"task_{day - 1}_{task}"
        valid_for_day = by_day[day - 1] if 1 <= day <= len(by_day) else []
        owners = [i for i, ids in enumerate(by_day) if wanted in ids]
        if wanted in valid_for_day:
            self.assertEqual(owners, [day - 1])
        else:
            self.assertNotIn(day - 1, owners)


if __name__ == "__main__":
    unittest.main()
