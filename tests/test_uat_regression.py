"""
tests/test_uat_regression.py
Regression tests for defects found during the 2026-12-04 UAT / security pass.

Each test pins one confirmed defect so it cannot silently return:
  R1  test runs wrote into the real user database
  R2  CORS allowed any origin (cross-site read of candidate sessions)
  R3  document upload had no size cap (25 MB accepted)
  R4  /api/sessions returned every row (480 KB for 1,615 sessions)
  R5  heuristic JD parser returned a skills line as the role title
  R6  heuristic resume parser returned "Candidate" for typical resumes
  R7  launch.bat killed any process listening on port 8000
  R8  UI interpolated stored candidate/role data into innerHTML unescaped (stored XSS)
  R9  UI never sent the bearer token when the sidecar runs in token mode
  R16 exam answers were keyed by array index; the scorer matches question_id (H2)
  R17 question bank screen read a flat list the agent never produced (H3)
  R18 loading a preset seeded fake exam answers, scores and dashboard figures (H1, H4)
  R19 'Instant Demo' wrote scores and verdicts instead of running the pipeline (H5)
  R20 long single-line input made parsing quadratic and blocked the sidecar (H6)
  R21 a source file carried a stray control byte from an unescaped string
"""

import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import asyncio
import base64
import json
import os
import re
import unittest

from html.parser import HTMLParser

from sidecar import server
from utils.database import DatabaseManager

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX_HTML = os.path.join(PROJECT_ROOT, "frontend", "dist", "index.html")
LAUNCH_BAT = os.path.join(PROJECT_ROOT, "launch.bat")


def _asgi(method, path, body=None, headers=None):
    """Calls the ASGI app in-process. Returns (status, response_headers dict, json_or_text)."""
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    req_headers = [(b"content-type", b"application/json"),
                   (b"content-length", str(len(raw_body)).encode("ascii"))]
    for k, v in (headers or []):
        req_headers.append((k.lower().encode("ascii"), v.encode("latin-1")))
    path, _, query = path.partition("?")
    scope = {"type": "http", "http_version": "1.1", "method": method, "path": path,
             "raw_path": path.encode("ascii"), "query_string": query.encode("ascii"),
             "headers": req_headers, "state": {}}
    sent = []

    async def send(msg):
        sent.append(msg)

    async def receive():
        return {"type": "http.request", "body": raw_body, "more_body": False}

    asyncio.run(server.app(scope, receive, send))
    status, resp_headers, parts = 500, {}, []
    for msg in sent:
        if msg["type"] == "http.response.start":
            status = msg["status"]
            resp_headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in msg.get("headers", [])}
        elif msg["type"] == "http.response.body":
            parts.append(msg.get("body", b""))
    raw = b"".join(parts)
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        data = raw.decode("utf-8", errors="ignore")
    return status, resp_headers, data


class TestR1TestIsolation(unittest.TestCase):
    def test_suite_uses_throwaway_database(self):
        real_db = os.path.join(PROJECT_ROOT, "data", "interviewiq.db")
        self.assertNotEqual(os.path.abspath(DatabaseManager.DB_PATH), os.path.abspath(real_db))


class TestR2CorsPolicy(unittest.TestCase):
    def test_foreign_origin_is_not_granted_cors(self):
        _, headers, _ = _asgi("GET", "/health", headers=[("Origin", "https://evil.example")])
        self.assertNotEqual(headers.get("access-control-allow-origin"), "*")
        self.assertNotIn("https://evil.example", headers.get("access-control-allow-origin", ""))

    def test_local_origin_is_granted_cors(self):
        _, headers, _ = _asgi("GET", "/health", headers=[("Origin", "http://127.0.0.1:8000")])
        self.assertEqual(headers.get("access-control-allow-origin"), "http://127.0.0.1:8000")


class TestR3UploadCap(unittest.TestCase):
    def test_oversized_upload_is_rejected(self):
        payload = base64.b64encode(b"A" * (11 * 1024 * 1024)).decode("ascii")
        status, _, _ = _asgi("POST", "/api/parse/document",
                             body={"filename": "big.txt", "file_base64": payload})
        self.assertEqual(status, 413)

    def test_normal_upload_still_accepted(self):
        payload = base64.b64encode(b"Priya Sharma\nMBA candidate. Python, SQL.").decode("ascii")
        status, _, data = _asgi("POST", "/api/parse/document",
                                body={"filename": "resume.txt", "file_base64": payload})
        self.assertEqual(status, 200)
        self.assertIn("Priya Sharma", data.get("text", ""))


class TestR4SessionsPagination(unittest.TestCase):
    def test_sessions_list_is_bounded_by_default(self):
        status, _, data = _asgi("GET", "/api/sessions")
        self.assertEqual(status, 200)
        self.assertLessEqual(len(data["sessions"]), 50)
        self.assertIn("total", data)

    def test_sessions_limit_and_offset(self):
        status, _, data = _asgi("GET", "/api/sessions?limit=2&offset=0")
        self.assertEqual(status, 200)
        self.assertLessEqual(len(data["sessions"]), 2)


class TestR5JdRoleHeuristic(unittest.TestCase):
    def setUp(self):
        from agents.jd_analyzer import JDAnalyzerAgent
        self.agent = JDAnalyzerAgent.__new__(JDAnalyzerAgent)

    def test_label_line_is_used(self):
        out = self.agent._generate_failsafe_jd("Role: Associate Product Manager\nMandatory: SQL, Python.")
        self.assertEqual(out["role_title"], "Associate Product Manager")

    def test_skills_line_containing_role_keyword_is_not_the_role(self):
        jd = "GlobalTech Consulting is hiring.\nPreferred: AWS, Tableau, Data Analyst tooling.\nMandatory: SQL."
        out = self.agent._generate_failsafe_jd(jd)
        self.assertNotIn("AWS", out["role_title"])

    def test_skills_line_is_never_the_role(self):
        jd = "Associate Product Manager.\nMandatory: SQL, Python, Agile.\nPreferred: AWS, Tableau."
        out = self.agent._generate_failsafe_jd(jd)
        self.assertNotIn("Tableau", out["role_title"])
        self.assertEqual(out["role_title"].rstrip("."), "Associate Product Manager")


class TestR6ResumeNameHeuristic(unittest.TestCase):
    def setUp(self):
        from agents.resume_reviewer import ResumeReviewerAgent
        self.agent = ResumeReviewerAgent.__new__(ResumeReviewerAgent)

    def test_name_on_first_line_is_extracted(self):
        out = self.agent._generate_failsafe_resume("Priya Sharma\nMBA candidate. Python, SQL.")
        self.assertEqual(out["candidate_name"], "Priya Sharma")

    def test_name_after_header_line_is_extracted(self):
        out = self.agent._generate_failsafe_resume("RESUME\nPriya Sharma\npriya@example.com\nPython, SQL")
        self.assertEqual(out["candidate_name"], "Priya Sharma")


class TestR7LauncherSafety(unittest.TestCase):
    def test_launcher_never_kills_by_port_alone(self):
        with open(LAUNCH_BAT, encoding="utf-8", errors="ignore") as fh:
            text = fh.read()
        self.assertNotRegex(text, r"taskkill\s+/f\s+/pid\s+%%a")
        self.assertIn("free_port.ps1", text)

    def test_port_script_only_stops_interviewiq_sidecar(self):
        script = os.path.join(PROJECT_ROOT, "scripts", "free_port.ps1")
        with open(script, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("sidecar\.server", text)
        self.assertIn("exit 2", text)


class TestR8UiEscapesStoredData(unittest.TestCase):
    def setUp(self):
        with open(INDEX_HTML, encoding="utf-8") as fh:
            self.html = fh.read()

    def test_escape_helper_exists(self):
        self.assertRegex(self.html, r"function\s+escapeHtml\s*\(|const\s+escapeHtml\s*=")

    def test_session_list_escapes_candidate_name(self):
        self.assertNotIn("${rawName}", self.html)

    def test_skill_and_evidence_are_escaped(self):
        self.assertNotIn("${skillName}", self.html)
        self.assertNotIn("${evidence}", self.html)

    def test_role_title_in_session_list_is_escaped(self):
        self.assertNotRegex(self.html, r"\$\{s\.role_title[^}]*\}")


class _TagBalance(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self):
        super().__init__()
        self.stack = []
        self.mismatches = []
        self.section_parents = {}

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        attrs = dict(attrs)
        if tag == "section" and attrs.get("id", "").startswith("step"):
            self.section_parents[attrs["id"]] = [t for t, _ in self.stack]
        self.stack.append((tag, self.getpos()[0]))

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()
        else:
            self.mismatches.append((self.getpos()[0], tag))


class TestR10MarkupStructure(unittest.TestCase):
    def setUp(self):
        with open(INDEX_HTML, encoding="utf-8") as fh:
            self.parser = _TagBalance()
            self.parser.feed(fh.read())

    def test_every_tag_is_closed_in_order(self):
        self.assertEqual(self.parser.mismatches, [])
        self.assertEqual(self.parser.stack, [])

    def test_all_wizard_steps_live_inside_main_column(self):
        for step in ("step1", "step2", "step3", "step4", "step5", "step6"):
            self.assertIn(step, self.parser.section_parents, step)
            self.assertIn("main", self.parser.section_parents[step], step)


class TestR9TokenInjection(unittest.TestCase):
    def tearDown(self):
        server.EXPECTED_BEARER_TOKEN = None

    def test_token_mode_injects_token_into_page(self):
        server.EXPECTED_BEARER_TOKEN = "unit-test-token"
        status, _, html = _asgi("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("window.IQ_API_TOKEN", html)
        self.assertIn("unit-test-token", html)

    def test_dev_mode_page_has_no_token(self):
        server.EXPECTED_BEARER_TOKEN = None
        status, _, html = _asgi("GET", "/")
        self.assertEqual(status, 200)
        self.assertNotIn("window.IQ_API_TOKEN =", html)


class TestR9UiBearerToken(unittest.TestCase):
    def test_ui_attaches_bearer_token_to_api_calls(self):
        with open(INDEX_HTML, encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("Authorization", html)
        self.assertIn("Bearer", html)


class TestR11FitFailsafeEvidence(unittest.TestCase):
    """The offline fit analysis may only report what the resume literally shows."""

    def setUp(self):
        from agents.fit_analyzer import FitAnalyzerAgent
        from agents.resume_reviewer import ResumeReviewerAgent
        from agents.jd_analyzer import JDAnalyzerAgent
        self.fit = FitAnalyzerAgent.__new__(FitAnalyzerAgent)
        with open(os.path.join(PROJECT_ROOT, "data", "samples", "sample_resume.txt"), encoding="utf-8") as fh:
            resume_text = fh.read()
        with open(os.path.join(PROJECT_ROOT, "data", "samples", "sample_jd.txt"), encoding="utf-8") as fh:
            jd_text = fh.read()
        self.resume = ResumeReviewerAgent.__new__(ResumeReviewerAgent)._generate_failsafe_resume(resume_text)
        self.jd = JDAnalyzerAgent.__new__(JDAnalyzerAgent)._generate_failsafe_jd(jd_text)

    def test_single_letter_skill_does_not_match_inside_words(self):
        from utils.heuristic_extractors import requirement_matches
        self.assertFalse(requirement_matches("Stakeholder Management and Reporting", ["R"]))
        self.assertTrue(requirement_matches("Python / R Scripting & Automation", ["R"]))

    def test_sample_resume_matches_are_evidence_based(self):
        out = self.fit._generate_failsafe_fit(self.resume, self.jd)
        statuses = [row["status"] for row in out["requirements_matrix"] if row["category"] == "Mandatory"]
        # Sample JD has five mandatory bullets; the resume evidences two of them. "Power BI and
        # Tableau" needs both unless worded as a choice, and only Tableau is on the resume.
        self.assertEqual(statuses.count("Matched"), 2)
        self.assertEqual(out["technical_rating"]["total_mandatory_count"], 5)
        self.assertEqual(out["technical_match_pct"], 40.0)
        self.assertTrue(any(row["status"] == "Missing" and "problem-solving" in row["requirement"].lower()
                            for row in out["requirements_matrix"]))

    def test_pdf_style_inputs_score_from_listed_skills(self):
        # Regression for F14: 'Skills: Python, PostgreSQL, ...' must be read as evidence.
        from agents.resume_reviewer import ResumeReviewerAgent
        from agents.jd_analyzer import JDAnalyzerAgent
        resume = ResumeReviewerAgent.__new__(ResumeReviewerAgent)._generate_failsafe_resume(
            "Priya Nair - Senior Backend Engineer\nSkills: Python, PostgreSQL, Docker, AWS, FastAPI, gRPC\n"
            "Experience: 6 years building distributed financial platforms.")
        jd = JDAnalyzerAgent.__new__(JDAnalyzerAgent)._generate_failsafe_jd(
            "FinTech Global - Senior Python Infrastructure Engineer\n"
            "Requirements: 4+ years Python, PostgreSQL, Docker, and AWS.\n"
            "Culture: High ownership, metric rigor, customer obsession.")
        self.assertIn("PostgreSQL", resume["technical_skills"])
        self.assertEqual([m["requirement"] for m in jd["mandatory_skills"]], ["Python", "PostgreSQL", "Docker", "AWS"])
        out = self.fit._generate_failsafe_fit(resume, jd)
        self.assertEqual(out["technical_match_pct"], 100.0)

    def test_jd_requirements_come_only_from_the_jd_text(self):
        from agents.jd_analyzer import JDAnalyzerAgent
        jd = JDAnalyzerAgent.__new__(JDAnalyzerAgent)._generate_failsafe_jd(
            "Mandatory: Go, plus Kafka\nPreferred: Terraform")
        blob = json.dumps(jd)
        self.assertNotIn("Quantitative Problem Solving", blob)
        self.assertNotIn("Financial Modeling", blob)
        self.assertEqual([m["requirement"] for m in jd["mandatory_skills"]], ["Go", "Kafka"])
        self.assertEqual([p["requirement"] for p in jd["preferred_skills"]], ["Terraform"])
        self.assertEqual(jd["domain_knowledge"], [])

    def test_no_requirements_means_empty_matrix_not_invented_baseline(self):
        out = self.fit._generate_failsafe_fit({"candidate_name": "Priya Sharma"}, {})
        self.assertEqual(out["requirements_matrix"], [])
        self.assertEqual(out["technical_match_pct"], 0.0)
        self.assertIn("did not yield parsable requirements", out["failsafe_reason"])
        self.assertNotIn("Financial Modeling & Valuation", json.dumps(out))

    def test_no_hardcoded_demo_content_is_emitted(self):
        out = self.fit._generate_failsafe_fit(self.resume, self.jd)
        blob = json.dumps(out)
        for fabricated in ("CAND-INT-101", "Automated Pipeline Scripting",
                           "Enterprise Quantitative Modeling Initiative", "First Class Distinction"):
            self.assertNotIn(fabricated, blob)

    def test_candidate_name_comes_from_resume_not_fixed_string(self):
        out = self.fit._generate_failsafe_fit(self.resume, self.jd)
        self.assertEqual(out["candidate_details"]["name"], "Rahul Sharma")
        self.assertNotIn("Aarav", json.dumps(out))


class TestR15DocxReadingOrder(unittest.TestCase):
    """Tables must come out where they sit in the document, not after every paragraph."""

    def _docx_bytes(self, build):
        import io
        import docx
        doc = docx.Document()
        build(doc)
        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()

    def _extract(self, data):
        from utils.document_parser import DocumentParser
        out = DocumentParser.extract_text_from_bytes(data, filename="resume.docx")
        self.assertTrue(out["success"], out)
        return out["text"]

    def test_table_between_paragraphs_keeps_its_position(self):
        def build(doc):
            doc.add_paragraph("Priya Nair")
            table = doc.add_table(rows=1, cols=2)
            table.cell(0, 0).text = "Skills"
            table.cell(0, 1).text = "Python, SQL"
            doc.add_paragraph("Experience")
            doc.add_paragraph("Built a forecasting model.")

        text = self._extract(self._docx_bytes(build))
        self.assertLess(text.index("Priya Nair"), text.index("Skills"))
        self.assertLess(text.index("Skills"), text.index("Experience"))
        self.assertLess(text.index("Experience"), text.index("Built a forecasting model"))

    def test_heading_markers_are_kept_in_body_order(self):
        def build(doc):
            doc.add_heading("Education", level=1)
            doc.add_paragraph("MBA, XYZ School of Management")
            table = doc.add_table(rows=1, cols=1)
            table.cell(0, 0).text = "Projects table row"
            doc.add_heading("Skills", level=2)

        text = self._extract(self._docx_bytes(build))
        self.assertTrue(text.startswith("# Education"))
        self.assertLess(text.index("Projects table row"), text.index("## Skills"))

    def test_merged_cell_is_emitted_once(self):
        def build(doc):
            table = doc.add_table(rows=1, cols=2)
            merged = table.cell(0, 0).merge(table.cell(0, 1))
            merged.text = "Merged banner"

        text = self._extract(self._docx_bytes(build))
        self.assertEqual(text.count("Merged banner"), 1)


class TestR12UiFitMapping(unittest.TestCase):
    def setUp(self):
        with open(INDEX_HTML, encoding="utf-8") as fh:
            self.html = fh.read()

    def test_fit_report_reads_the_api_field_that_exists(self):
        self.assertIn("requirements_matrix", self.html)
        self.assertNotIn("fit.matched_skills", self.html)
        self.assertNotIn("fit.total_required_skills", self.html)

    def test_no_fabricated_fallback_scores_in_fit_views(self):
        self.assertNotRegex(self.html, r"technical_match_pct\s*\|\|\s*\d+")

    def test_profile_name_uses_api_key(self):
        self.assertNotIn("appState.profile?.name", self.html)


class TestR16ExamAnswerContract(unittest.TestCase):
    def test_scorer_matches_answers_by_question_id(self):
        from agents.online_test_agent import OnlineTestAgent
        questions = [{"question_id": i, "topic": "T", "correct_option": "B"} for i in (1, 2, 3)]
        result = OnlineTestAgent(api_key=None).score_test(questions, {"1": "B", "2": "B", "3": "A"})
        self.assertEqual(result["score"], 2)
        self.assertEqual(result["percentage"], 66.7)

    def test_ui_builds_the_score_payload_in_one_place(self):
        with open(INDEX_HTML, encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("function buildScorePayload", html)
        self.assertIn("body: JSON.stringify(buildScorePayload())", html)
        self.assertNotIn("user_answers: appState.userAnswers", html)
        self.assertIn("userAnswers[q.question_id ?? i + 1]", html)
        # The exam renderer must accept the object-shaped options the API returns.
        self.assertNotIn("(q.options || []).map", html)
        self.assertIn("Object.keys(q.options || {})", html)


class TestR17QuestionBankFlatList(unittest.TestCase):
    def test_flatten_builds_categorised_questions_and_skips_empty_text(self):
        from agents.question_bank import flatten_question_bank
        qb = {
            "technical_questions": [{"question": "Q1", "topic_tag": "Python",
                                     "ideal_answer_framework": "Explain the GIL."}],
            "conceptual_questions": [{"question": "C1"}],
            "problem_solving_questions": [{"scenario": "S1", "evaluation_criteria": "Trade-offs"}],
            "behavioral_questions": [{"question": "B1", "evaluation_criteria": "Ownership"}],
            "resume_based_questions": [{"question": ""}],
        }
        out = flatten_question_bank(qb)
        self.assertEqual([q["question"] for q in out["questions"]], ["Q1", "C1", "S1", "B1"])
        self.assertEqual([q["category"] for q in out["questions"]],
                         ["core_technical", "core_technical", "system_design", "behavioral"])
        self.assertEqual([q["id"] for q in out["questions"]], [1, 2, 3, 4])
        self.assertEqual(out["questions"][0]["situation"], "Explain the GIL.")

    def test_flatten_keeps_bucketed_lists_intact(self):
        from agents.question_bank import flatten_question_bank
        qb = {"technical_questions": [{"question": "Q1"}]}
        out = flatten_question_bank(qb)
        self.assertEqual(out["technical_questions"], [{"question": "Q1"}])


def _function_body(html, name, stop):
    start = html.index(f"function {name}(")
    return html[start:html.index(stop, start)]


class TestR18NoSeededAnalysisState(unittest.TestCase):
    def setUp(self):
        with open(INDEX_HTML, encoding="utf-8") as fh:
            self.html = fh.read()

    def test_preset_load_assigns_only_null_or_empty_state(self):
        body = _function_body(self.html, "clearAnalysisState", "function resetStepBadges(")
        assignments = re.findall(r"appState\.\w+\s*=\s*([^;]+);", body)
        self.assertTrue(assignments)
        for value in assignments:
            # Empty containers only: null, an empty object, or an empty Set (saved checklist ids).
            self.assertIn(value.strip(), ("null", "{}", "new Set()"), f"seeded value found: {value}")

    def test_no_hardcoded_exam_result_or_answers(self):
        self.assertNotIn("percentage: 87", self.html)
        self.assertNotIn("score: 26", self.html)
        self.assertNotIn('appState.userAnswers[i] = "B"', self.html)

    def test_composite_never_substitutes_a_default_test_score(self):
        self.assertNotIn("percentage || 78", self.html)
        self.assertNotIn("|| 78", self.html)

    def test_static_fit_cards_carry_no_claims(self):
        for claim in ("88% Match", "High Corporate Synergy", "RAG Ingestion Active",
                      "Job Spec Synced", "Profile Extracted"):
            self.assertNotIn(claim, self.html, claim)
        # The breadcrumb may show the selected preset name; the fit card itself must be a placeholder.
        self.assertRegex(self.html, r'id="fitTargetRole"[^>]*>Awaiting analysis<')
        self.assertRegex(self.html, r'id="fitCultureScore"[^>]*>Not scored<')
        # Scorecard dimension bars had fixed 82/88/92/70% values with no data source.
        for value in ("82%", "88%", "92%", "70%"):
            self.assertNotIn(f"width: {value}", self.html)
            self.assertNotIn(f">{value}</span>", self.html)
        self.assertNotIn("High (Level 3)", self.html)


class TestR19InstantDemoRunsRealPipeline(unittest.TestCase):
    def test_demo_loads_sample_and_calls_the_real_run(self):
        with open(INDEX_HTML, encoding="utf-8") as fh:
            html = fh.read()
        body = _function_body(html, "runInstantDemoPipeline", "// Fast Track")
        self.assertIn("runFullPipeline()", body)
        for forbidden in ("score", "userAnswers[", "testResults =", "verdict", "flaggedQuestions["):
            self.assertNotIn(forbidden, body, forbidden)


class TestR20LongLineParsing(unittest.TestCase):
    def test_failsafe_resume_stays_fast_on_long_single_lines(self):
        import time
        from agents.resume_reviewer import ResumeReviewerAgent
        agent = ResumeReviewerAgent(api_key=None)
        n = 200000
        for body in ("1" * n, "a" * n, "1 " * (n // 2), "a." * (n // 2)):
            start = time.monotonic()
            agent._generate_failsafe_resume("Jane Doe\n" + body)
            self.assertLess(time.monotonic() - start, 5.0, f"slow on pattern starting {body[:4]!r}")

    def test_metric_detection_still_matches_real_figures(self):
        pattern = re.compile(r"(?<![\d.])\d{1,12}(?:\.\d{1,6})?\s{0,3}(%|x|percent|million|k\b|lakh|crore)", re.IGNORECASE)
        self.assertTrue(pattern.search("Cut costs by 11.2%"))
        self.assertTrue(pattern.search("Reduced latency to 20 ms (15k users)"))
        self.assertFalse(pattern.search("no metric here"))


class TestR21SourceIntegrity(unittest.TestCase):
    def test_no_control_bytes_in_project_python_sources(self):
        bad = {0x08, 0x0C, 0x07, 0x0B} | set(range(0x0E, 0x20))
        offenders = []
        for root, dirs, files in os.walk(PROJECT_ROOT):
            dirs[:] = [d for d in dirs if d not in (".venv", "venv", "node_modules", ".git", "__pycache__")]
            for name in files:
                if name.endswith(".py"):
                    path = os.path.join(root, name)
                    with open(path, "rb") as fh:
                        if any(b in bad for b in fh.read()):
                            offenders.append(os.path.relpath(path, PROJECT_ROOT))
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
