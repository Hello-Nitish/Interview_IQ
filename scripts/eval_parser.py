"""
scripts/eval_parser.py
Scores the document parser on the labelled corpus (tests/fixtures/parser_corpus/truth.json).

Metrics per file:
  read         extraction succeeded (or, for blank files, failed cleanly with no_text)
  words        share of expected words present as separate tokens (glued words count as missing)
  mixed        lines that join text from two different columns (two-column files only)
  sections     share of expected section headings that the section splitter finds
  skills       share of expected skills found inside the detected Skills section
  contact      expected email and phone found anywhere in the text
  name         the name heuristic returns the expected name

Usage:
  python scripts/eval_parser.py                      # current parser
  python scripts/eval_parser.py --ref ckpt/pre-parser-rebuild   # also score the parser at a git ref
  python scripts/eval_parser.py --ref <ref> --write  # write docs/PARSER_EVAL.md
  python scripts/eval_parser.py --dir <folder>       # your own files with a truth.json in the folder
"""

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from utils.heuristic_extractors import (EMAIL_PATTERN, clean_lines, extract_listed_skills,  # noqa: E402
                                        extract_name, split_sections)

CORPUS = os.path.join(ROOT, "tests", "fixtures", "parser_corpus")
TOKEN = re.compile(r"[\w.+@%'&/-]+")


def _tokens(text: str) -> set:
    return {t.lower().strip(",.;:()|\"'") for t in TOKEN.findall(text or "")}


def _load_parser_at(ref: str):
    source = subprocess.run(["git", "show", f"{ref}:utils/document_parser.py"], cwd=ROOT,
                            capture_output=True, text=True, encoding="utf-8", check=True).stdout
    tmp = os.path.join(tempfile.mkdtemp(), "document_parser_ref.py")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(source)
    spec = importlib.util.spec_from_file_location("document_parser_ref", tmp)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.DocumentParser


def score_file(parser, path: str, truth: Dict[str, Any]) -> Dict[str, Any]:
    with open(path, "rb") as fh:
        data = fh.read()
    started = time.perf_counter()
    result = parser.extract_text_from_bytes(data, os.path.basename(path))
    elapsed = time.perf_counter() - started
    text = result.get("text", "") if result.get("success") else ""
    row: Dict[str, Any] = {"file": os.path.basename(path), "ms": round(elapsed * 1000)}

    if truth.get("no_text"):
        row["read"] = (not result.get("success")) and bool(result.get("no_text"))
        return row
    row["read"] = bool(result.get("success")) and bool(text)

    toks = _tokens(text)
    words = [w.lower().strip(",.;:()|\"'") for w in truth.get("words", [])]
    row["words"] = sum(1 for w in words if w in toks) / len(words) if words else 1.0

    groups = truth.get("column_groups")
    if groups:
        a = {w.lower().strip(",.;:") for w in groups[0]}
        b = {w.lower().strip(",.;:") for w in groups[1]}
        only_a, only_b = a - b, b - a
        row["mixed"] = sum(1 for ln in text.splitlines() if _tokens(ln) & only_a and _tokens(ln) & only_b)

    lines = clean_lines(text)
    sections = split_sections(lines)
    expected_sections = truth.get("sections", [])
    row["sections"] = (sum(1 for s in expected_sections if s in sections) / len(expected_sections)
                       if expected_sections else 1.0)

    expected_skills = [s.lower() for s in truth.get("skills", [])]
    found_skills = {s.lower() for s in extract_listed_skills(sections.get("skills", []))}
    row["skills"] = (sum(1 for s in expected_skills if s in found_skills) / len(expected_skills)
                     if expected_skills else 1.0)

    contact_ok = True
    if truth.get("email"):
        contact_ok &= truth["email"].lower() in {e.lower() for e in EMAIL_PATTERN.findall(text)}
    if truth.get("phone"):
        contact_ok &= re.sub(r"\D", "", truth["phone"]) in re.sub(r"\D", "", text)
    row["contact"] = contact_ok
    if truth.get("name"):
        row["name"] = (extract_name(lines) or "").strip().lower() == truth["name"].lower()
    row["engine"] = (result.get("layout") or {}).get("engine", "?")
    return row


def score_corpus(parser, folder: str) -> List[Dict[str, Any]]:
    with open(os.path.join(folder, "truth.json"), encoding="utf-8") as fh:
        truth = json.load(fh)
    rows = []
    for filename, expected in truth.items():
        path = os.path.join(folder, filename)
        if expected.get("ocr"):
            try:
                from utils.ocr import ocr_available
                if not ocr_available() and parser.__module__ == "utils.document_parser":
                    rows.append({"file": filename, "skipped": "OCR extra not installed"})
                    continue
            except Exception:
                pass
        rows.append(score_file(parser, path, expected))
    return rows


def _fmt(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "**no**"
    if isinstance(value, float):
        return f"{value:.0%}" if value >= 0.995 else f"**{value:.0%}**"
    if isinstance(value, int):
        return str(value) if value == 0 else f"**{value}**"
    return str(value)


def to_markdown(rows: List[Dict[str, Any]]) -> str:
    cols = ["file", "read", "words", "mixed", "sections", "skills", "contact", "name", "engine", "ms"]
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        if r.get("skipped"):
            out.append(f"| {r['file']} | skipped: {r['skipped']} |" + " |" * (len(cols) - 2))
            continue
        cells = [r["file"]] + [_fmt(r.get(c)) for c in cols[1:-2]] + [str(r.get("engine", "-")), str(r.get("ms", "-"))]
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=CORPUS)
    ap.add_argument("--ref", help="git ref whose utils/document_parser.py is scored for comparison")
    ap.add_argument("--write", action="store_true", help="write docs/PARSER_EVAL.md")
    args = ap.parse_args()

    from utils.document_parser import DocumentParser
    current = score_corpus(DocumentParser, args.dir)
    report = ["## Current parser", "", to_markdown(current)]
    if args.ref:
        before = score_corpus(_load_parser_at(args.ref), args.dir)
        report = [f"## Parser at `{args.ref}`", "", to_markdown(before), ""] + report
    text = "\n".join(report)
    print(text)

    if args.write:
        doc = os.path.join(ROOT, "docs", "PARSER_EVAL.md")
        header = (
            "# Parser Evaluation\n\n"
            "Generated by `python scripts/eval_parser.py"
            + (f" --ref {args.ref}" if args.ref else "") + " --write`.\n\n"
            "The corpus is synthetic: one invented candidate in the layouts that break naive extraction "
            "(see `scripts/build_parser_corpus.py`). It measures layout handling, not accuracy on real "
            "resumes. To score real, anonymised resumes, put them in a git-ignored folder with a "
            "`truth.json` in the same format and run `--dir <folder>`.\n\n"
            "Bold cells are below target. `mixed` counts lines that join two columns (0 is correct).\n\n")
        with open(doc, "w", encoding="utf-8") as fh:
            fh.write(header + text + "\n")
        print(f"\nWrote {doc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
