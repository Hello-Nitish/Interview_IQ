"""
InterviewIQ Python DirectML Sidecar Microservice.
High-performance local HTTP server exposing agentic evaluation pipelines,
DirectML hardware acceleration, and SQLite persistence to the Wails Go runtime.
"""

import argparse
import base64
import json
import logging
import os
import re
import sys
from typing import Any, Dict, Optional

# Ensure project root is in sys.path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Standard logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("InterviewIQ.Sidecar")

# Starlette / FastAPI imports
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

# Import DirectML modules
from sidecar.directml.engine import get_directml_engine
from sidecar.directml.embeddings import get_embeddings_engine
from sidecar.directml.whisper_stt import get_speech_engine

# Import Agents & Orchestration
from orchestrator.orchestrator import Orchestrator
from agents.online_test_agent import OnlineTestAgent
from agents.company_intel_agent import CompanyIntelAgent

# Import Utilities
from utils.api_quota_manager import APIQuotaManager
from utils.database import DatabaseManager
from utils.pdf_exporter import PDFDossierExporter
from utils.document_parser import DocumentParser
from utils.parse_readability import analyze_parse_readability
from utils.content_score import score_content
from agents.content_coach import ContentCoachAgent, add_advice
from utils.audit_log import audit
from utils.bullet_review import review_bullets
from utils import data_retention, export_bundle, rubric_packs, webhook
from utils.keyword_coverage import analyze_keyword_coverage
from utils.session_manager import SessionManager
from utils import review as review_tools

# Global token storage
EXPECTED_BEARER_TOKEN: Optional[str] = None
GLOBAL_ORCHESTRATOR = Orchestrator()


def verify_bearer_auth(request: Request) -> Optional[JSONResponse]:
    """Validates authorization bearer header against runtime token."""
    if not EXPECTED_BEARER_TOKEN:
        return None  # Dev mode without token restriction

    auth_header = request.headers.get("Authorization", "")
    client = request.client.host if request.client else None
    if not auth_header.startswith("Bearer "):
        audit("auth_failure", reason="missing_token", path=request.url.path, method=request.method, client=client)
        return JSONResponse({"error": "Unauthorized: Missing Bearer Token"}, status_code=401)

    token = auth_header[7:].strip()
    if token != EXPECTED_BEARER_TOKEN:
        audit("auth_failure", reason="invalid_token", path=request.url.path, method=request.method, client=client)
        return JSONResponse({"error": "Forbidden: Invalid Bearer Token"}, status_code=403)

    return None


MAX_JSON_BYTES = 4 * 1024 * 1024  # JSON request body cap for /api routes (parse route has its own)


class RequestBodyError(Exception):
    """Carries the ready-made error response for a request body that cannot be used."""

    def __init__(self, response: JSONResponse):
        super().__init__("invalid request body")
        self.response = response


async def read_json_body(request: Request) -> dict:
    """
    Returns the JSON object sent in the request body. An empty body is {}.
    Raises RequestBodyError: 413 for a body over MAX_JSON_BYTES, 400 for malformed JSON or a non-object.
    """
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_JSON_BYTES:
        raise RequestBodyError(JSONResponse({"error": "Request body too large"}, status_code=413))
    raw = await request.body()
    if len(raw) > MAX_JSON_BYTES:
        raise RequestBodyError(JSONResponse({"error": "Request body too large"}, status_code=413))
    if not raw.strip():
        return {}
    try:
        body = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise RequestBodyError(JSONResponse({"error": "Request body must be valid JSON"}, status_code=400))
    if not isinstance(body, dict):
        raise RequestBodyError(JSONResponse({"error": "Request body must be a JSON object"}, status_code=400))
    return body


def wrong_type(body: dict, expected: type, *names: str) -> Optional[JSONResponse]:
    """A 400 for the first named field that is present but not of the expected type.

    Checked before anything is stored: a bad value kept in the orchestrator state broke
    every later request that read it.
    """
    for name in names:
        value = body.get(name)
        if value is not None and not isinstance(value, expected):
            kind = "a JSON object" if expected is dict else "a string"
            return JSONResponse({"error": f"{name} must be {kind}"}, status_code=400)
    return None


# ----------------------------------------------------------------------
# Route Handlers
# ----------------------------------------------------------------------

async def health_check(request: Request) -> JSONResponse:
    """Public health probe for Go process manager."""
    dml_info = get_directml_engine().get_device_info()
    return JSONResponse({
        "status": "ok",
        "service": "InterviewIQ DirectML Sidecar",
        "version": "1.0.0",
        "directml": dml_info,
        "database_connected": True,
    })


async def validate_api_key(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    key = str(body.get("api_key", "")).strip()
    if not key:
        return JSONResponse({"valid": False, "message": "API key cannot be empty"}, status_code=400)
    if body.get("consent") is not True:
        return JSONResponse({"valid": False, "message": (
            "Consent required: using a Gemini key sends resume and job description text to Google. "
            "Confirm the privacy notice first.")}, status_code=400)
    audit("gemini_consent_given")

    is_valid, msg = APIQuotaManager.validate_api_key(key)
    audit("api_key_validated", valid=bool(is_valid))  # never the key itself
    if is_valid:
        GLOBAL_ORCHESTRATOR.set_api_key(key)
        active_model = APIQuotaManager.get_active_model()
        return JSONResponse({"valid": True, "message": msg, "active_model": active_model})
    return JSONResponse({"valid": False, "message": msg}, status_code=400)


async def get_telemetry(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    stats = APIQuotaManager.get_telemetry_stats()
    dml_info = get_directml_engine().get_device_info()
    stats["directml"] = dml_info
    return JSONResponse(stats)


async def run_onboarding(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    bad = wrong_type(body, str, "resume_text", "jd_text", "api_key")
    if bad:
        return bad
    resume_text = body.get("resume_text", "")
    jd_text = body.get("jd_text", "")

    if not resume_text or not jd_text:
        return JSONResponse({"error": "resume_text and jd_text are required"}, status_code=400)

    api_key = body.get("api_key")
    if api_key:
        if body.get("consent") is not True:
            return JSONResponse({"error": "Consent is required before a Gemini key is used."}, status_code=400)
        GLOBAL_ORCHESTRATOR.set_api_key(api_key)

    # Every onboarding is a new evaluation. Reusing the id overwrote the previous candidate
    # and handed their test results to the next one.
    GLOBAL_ORCHESTRATOR.session_id, GLOBAL_ORCHESTRATOR.state = SessionManager.new_session()
    GLOBAL_ORCHESTRATOR.ingest_data(resume_text, jd_text)
    profile = GLOBAL_ORCHESTRATOR.run_resume_review()
    jd_analysis = GLOBAL_ORCHESTRATOR.run_jd_analysis()

    # Company Intel analysis if present
    company_name = jd_analysis.get("company_name", "")
    culture_fit = {}
    if company_name:
        company_agent = CompanyIntelAgent(api_key=GLOBAL_ORCHESTRATOR.api_key)
        culture_fit = company_agent.get_company_intelligence(company_name, jd_analysis.get("role_title", "Candidate"))

    return JSONResponse({
        "status": "success",
        "profile": profile,
        "jd_analysis": jd_analysis,
        "culture_fit": culture_fit,
        "session_id": GLOBAL_ORCHESTRATOR.session_id,
    })


async def run_fit_analysis(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    bad = wrong_type(body, dict, "profile", "jd_analysis")
    if bad:
        return bad
    profile = body.get("profile") or GLOBAL_ORCHESTRATOR.state.get("profile")
    jd_analysis = body.get("jd_analysis") or GLOBAL_ORCHESTRATOR.state.get("jd_analysis")

    if not profile or not jd_analysis:
        return JSONResponse({"error": "profile and jd_analysis are required"}, status_code=400)

    GLOBAL_ORCHESTRATOR.state["profile"] = profile
    GLOBAL_ORCHESTRATOR.state["jd_analysis"] = jd_analysis

    fit_report = GLOBAL_ORCHESTRATOR.run_fit_analysis()
    return JSONResponse({"status": "success", "fit_report": fit_report})


async def run_question_bank(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    bad = wrong_type(body, dict, "jd_analysis", "profile", "fit_report")
    if bad:
        return bad
    jd_analysis = body.get("jd_analysis") or GLOBAL_ORCHESTRATOR.state.get("jd_analysis")
    profile = body.get("profile") or GLOBAL_ORCHESTRATOR.state.get("profile")
    fit_report = body.get("fit_report") or GLOBAL_ORCHESTRATOR.state.get("fit_report")

    if not jd_analysis:
        return JSONResponse({"error": "jd_analysis is required"}, status_code=400)

    GLOBAL_ORCHESTRATOR.state["jd_analysis"] = jd_analysis
    if profile:
        GLOBAL_ORCHESTRATOR.state["profile"] = profile
    if fit_report:
        GLOBAL_ORCHESTRATOR.state["fit_report"] = fit_report

    qb = GLOBAL_ORCHESTRATOR.generate_question_bank()
    return JSONResponse({"status": "success", "question_bank": qb})


async def run_online_test(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    bad = wrong_type(body, dict, "question_bank", "jd_analysis")
    if bad:
        return bad
    qb = body.get("question_bank") or GLOBAL_ORCHESTRATOR.state.get("question_bank")
    jd_analysis = body.get("jd_analysis") or GLOBAL_ORCHESTRATOR.state.get("jd_analysis")

    if not qb or not jd_analysis:
        return JSONResponse({"error": "question_bank and jd_analysis are required"}, status_code=400)

    agent = OnlineTestAgent(api_key=GLOBAL_ORCHESTRATOR.api_key)
    test_suite = agent.generate_test(
        checklist=qb.get("topic_checklist", []),
        jd_title=jd_analysis.get("role_title", "Candidate"),
        num_questions=30,
    )
    GLOBAL_ORCHESTRATOR.state["online_test"] = test_suite
    return JSONResponse({"status": "success", "online_test": test_suite})


async def score_online_test(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    bad = wrong_type(body, dict, "user_answers")
    if bad:
        return bad
    test_questions = body.get("test_questions")
    if test_questions is not None and not (
            isinstance(test_questions, list) and all(isinstance(q, dict) for q in test_questions)):
        return JSONResponse({"error": "test_questions must be a list of objects"}, status_code=400)
    if not test_questions and "online_test" in GLOBAL_ORCHESTRATOR.state:
        test_questions = GLOBAL_ORCHESTRATOR.state["online_test"].get("questions", [])

    user_answers = body.get("user_answers", {})
    if not test_questions:
        return JSONResponse({"error": "test_questions required"}, status_code=400)

    agent = OnlineTestAgent(api_key=GLOBAL_ORCHESTRATOR.api_key)
    test_results = agent.score_test(test_questions, user_answers)
    GLOBAL_ORCHESTRATOR.state["test_results"] = test_results
    if GLOBAL_ORCHESTRATOR.state.get("profile"):  # a real evaluation: keep the attempt with it
        SessionManager.save_session(GLOBAL_ORCHESTRATOR.session_id, GLOBAL_ORCHESTRATOR.state)
        DatabaseManager.record_test_attempt(GLOBAL_ORCHESTRATOR.session_id, 1,
                                            {"questions": test_questions}, test_results, user_answers)
    return JSONResponse({"status": "success", "test_results": test_results})


async def run_feedback(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    bad = wrong_type(body, dict, "fit_report", "test_results") or wrong_type(body, str, "candidate_name")
    if bad:
        return bad
    fit_report = body.get("fit_report") or GLOBAL_ORCHESTRATOR.state.get("fit_report") or GLOBAL_ORCHESTRATOR.state.get("fit_data")
    test_results = body.get("test_results") or GLOBAL_ORCHESTRATOR.state.get("test_results")
    name = body.get("candidate_name") or GLOBAL_ORCHESTRATOR.state.get("profile", {}).get("name", "Candidate")

    if not fit_report:
        return JSONResponse({"error": "fit_report is required"}, status_code=400)

    GLOBAL_ORCHESTRATOR.state["fit_report"] = fit_report
    GLOBAL_ORCHESTRATOR.state["fit_data"] = fit_report
    if test_results:
        GLOBAL_ORCHESTRATOR.state["test_results"] = test_results

    feedback = GLOBAL_ORCHESTRATOR.run_feedback(candidate_name=name)
    return JSONResponse({"status": "success", "feedback": feedback})


async def run_curriculum(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    bad = wrong_type(body, dict, "feedback", "jd_analysis")
    if bad:
        return bad
    feedback = body.get("feedback") or GLOBAL_ORCHESTRATOR.state.get("feedback")
    jd_analysis = body.get("jd_analysis") or GLOBAL_ORCHESTRATOR.state.get("jd_analysis") or GLOBAL_ORCHESTRATOR.state.get("jd_data")

    if not feedback or not jd_analysis:
        return JSONResponse({"error": "feedback and jd_analysis are required"}, status_code=400)

    GLOBAL_ORCHESTRATOR.state["feedback"] = feedback
    GLOBAL_ORCHESTRATOR.state["jd_analysis"] = jd_analysis
    if "jd_data" not in GLOBAL_ORCHESTRATOR.state:
        GLOBAL_ORCHESTRATOR.state["jd_data"] = jd_analysis

    curriculum = GLOBAL_ORCHESTRATOR.generate_micro_curriculum()
    return JSONResponse({"status": "success", "curriculum": curriculum})


async def toggle_curriculum_task(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    bad = wrong_type(body, str, "session_id")
    if bad:
        return bad
    sess_id = body.get("session_id") or GLOBAL_ORCHESTRATOR.session_id
    try:
        day_num = int(body.get("day_number", 1))
    except (TypeError, ValueError, OverflowError):
        return JSONResponse({"error": "day_number must be an integer"}, status_code=400)
    task_id = str(body.get("task_id", ""))
    completed = bool(body.get("completed", False))

    res = DatabaseManager.toggle_curriculum_task(sess_id, day_num, task_id, completed)
    if not res.get("success"):
        return JSONResponse({"error": res.get("error", "Task not found in this curriculum")}, status_code=404)
    return JSONResponse({"status": "success", "completed": completed, "progress": res})


async def transcribe_voice(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    audio_b64 = body.get("audio_base64", "")
    if not audio_b64 or not isinstance(audio_b64, str):
        return JSONResponse({"error": "audio_base64 is required"}, status_code=400)
    # Transcription sends the audio to Google, so it needs the person's explicit agreement.
    if body.get("consent") is not True:
        return JSONResponse({"error": "Consent is required before audio is sent to Google for "
                                      "transcription."}, status_code=400)

    if body.get("chunk") in (None, 0):  # once per recording, not once per chunk
        audit("voice_transcription_consent", client=request.client.host if request.client else "")
    speech_eng = get_speech_engine()
    res = await run_in_threadpool(speech_eng.transcribe_base64, audio_b64)
    return JSONResponse(res)


async def analyze_voice_text(request: Request) -> JSONResponse:
    """Delivery metrics for a transcript assembled from chunks. Text only; nothing leaves this computer."""
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    transcript = body.get("transcript")
    if not isinstance(transcript, str) or not transcript.strip():
        return JSONResponse({"error": "transcript is required"}, status_code=400)
    if len(transcript) > MAX_COVERAGE_CHARS:
        return JSONResponse({"error": "transcript is too long"}, status_code=413)
    try:
        duration = float(body.get("duration_seconds", 0))
    except (TypeError, ValueError):
        return JSONResponse({"error": "duration_seconds must be a number"}, status_code=400)
    if not 0 <= duration <= 3600:
        return JSONResponse({"error": "duration_seconds must be between 0 and 3600"}, status_code=400)

    return JSONResponse(get_speech_engine().analyze_text_speech_metrics(transcript, duration))


async def semantic_similarity(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    query = body.get("query", "")
    candidates = body.get("candidates", [])
    if not isinstance(query, str) or not isinstance(candidates, list) or not all(
            isinstance(c, str) for c in candidates):
        return JSONResponse({"error": "query must be a string and candidates a list of strings"}, status_code=400)

    embed_eng = get_embeddings_engine()
    ranked = embed_eng.rank_matches(query, candidates)
    return JSONResponse({"status": "success", "matches": ranked})


async def export_pdf(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    bad = wrong_type(body, str, "type", "candidate_name", "role_title") or wrong_type(body, dict, "fit_report")
    if bad:
        return bad
    doc_type = body.get("type", "fit_report")

    if doc_type == "fit_report":
        fit_report = body.get("fit_report") or GLOBAL_ORCHESTRATOR.state.get("fit_report") or GLOBAL_ORCHESTRATOR.state.get("fit_data", {})
        if not fit_report:
            return JSONResponse({"error": "No fit report to export. Run the fit analysis first."}, status_code=400)
        cand_name = body.get("candidate_name") or (GLOBAL_ORCHESTRATOR.state.get("profile") or {}).get("name") or "Candidate"
        role_t = body.get("role_title") or (GLOBAL_ORCHESTRATOR.state.get("jd_analysis") or {}).get("role_title") or "Target Role"
        try:
            pdf_bytes = PDFDossierExporter.generate_fit_report_pdf(
                fit_data=fit_report,
                candidate_name=cand_name,
                role_title=role_t,
            )
        except (TypeError, ValueError, AttributeError):
            return JSONResponse({"error": "The fit report has fields in an unexpected form."}, status_code=400)
    else:
        if not GLOBAL_ORCHESTRATOR.state:
            return JSONResponse({"error": "No analysis to export. Run the pipeline first."}, status_code=400)
        combined_state = dict(GLOBAL_ORCHESTRATOR.state)
        if "fit_report" in combined_state and "fit_data" not in combined_state:
            combined_state["fit_data"] = combined_state["fit_report"]
        if "profile" in combined_state:
            combined_state["resume_data"] = combined_state["profile"]
            profile = combined_state["profile"]
            combined_state["candidate_name"] = profile.get("candidate_name") or profile.get("name") or "Candidate"
        if "jd_analysis" in combined_state:
            combined_state["jd_data"] = combined_state["jd_analysis"]
        pdf_bytes = PDFDossierExporter.generate_dossier_pdf(combined_state)

    b64_pdf = base64.b64encode(pdf_bytes).decode("utf-8")
    return JSONResponse({
        "status": "success",
        "filename": f"InterviewIQ_{doc_type}.pdf",
        "pdf_base64": b64_pdf,
        "byte_size": len(pdf_bytes),
    })


async def list_sessions(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        limit = int(request.query_params.get("limit", 50))
        offset = int(request.query_params.get("offset", 0))
    except ValueError:
        return JSONResponse({"error": "limit and offset must be integers"}, status_code=400)
    if not (-2**31 <= limit < 2**31 and -2**31 <= offset < 2**31):
        return JSONResponse({"error": "limit and offset are out of range"}, status_code=400)
    sessions = DatabaseManager.list_sessions(limit=limit, offset=offset)
    return JSONResponse({
        "sessions": sessions,
        "total": DatabaseManager.count_sessions(),
        "limit": max(1, min(limit, 200)),
        "offset": max(0, offset),
    })


async def load_session(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    sess_id = request.path_params.get("session_id", "")
    state = DatabaseManager.load_session_state(sess_id)
    if state:
        GLOBAL_ORCHESTRATOR.session_id = sess_id
        GLOBAL_ORCHESTRATOR.state = state
        payload: Dict[str, Any] = {"status": "success", "state": state}
        # Saved checklist progress lives in curriculum_plans, not in the session state.
        plan_row = DatabaseManager.get_curriculum_plan(sess_id)
        if plan_row:
            payload["curriculum_progress"] = {
                "checked_items": plan_row.get("checked_items_list", []),
                "days_completed": plan_row.get("days_completed", 0),
            }
        return JSONResponse(payload)
    return JSONResponse({"error": "Session not found"}, status_code=404)


MAX_UPLOAD_BYTES = 10 * 1024 * 1024          # decoded document size cap
MAX_REQUEST_BYTES = 16 * 1024 * 1024         # raw body cap (base64 adds ~33%)
ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".html", ".htm", ".rtf", ".odt"}


async def parse_document(request: Request) -> JSONResponse:
    """
    Extracts structured clean text from uploaded PDF, DOCX, TXT, or Markdown documents.
    Supports JSON with base64 payload or multipart/form-data.
    """
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    declared_length = request.headers.get("content-length", "")
    if declared_length.isdigit() and int(declared_length) > MAX_REQUEST_BYTES:
        return JSONResponse({"error": "Request body too large"}, status_code=413)

    content_type = request.headers.get("content-type", "")
    filename = "document.pdf"
    file_bytes = b""
    doc_type = "resume"

    if "multipart/form-data" in content_type:
        form = await request.form()
        uploaded_file = form.get("file")
        if uploaded_file and hasattr(uploaded_file, "read"):
            file_bytes = await uploaded_file.read()
            filename = getattr(uploaded_file, "filename", "document.pdf")
        doc_type = str(form.get("doc_type", "resume"))
    else:
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            return JSONResponse({"error": "Request body must be a JSON object"}, status_code=400)
        bad = wrong_type(body, str, "filename", "doc_type", "file_base64")
        if bad:
            return bad
        filename = body.get("filename", "document.pdf")
        doc_type = body.get("doc_type", "resume")
        raw_b64 = body.get("file_base64", "")
        if not raw_b64:
            return JSONResponse({"error": "file_base64 or uploaded file is required"}, status_code=400)
        # Strip data URL prefix if present (e.g. data:application/pdf;base64,...)
        if "," in raw_b64:
            raw_b64 = raw_b64.split(",", 1)[1]
        try:
            file_bytes = base64.b64decode(raw_b64)
        except Exception as e:
            return JSONResponse({"error": f"Invalid base64 payload: {str(e)}"}, status_code=400)

    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS:
        return JSONResponse({"error": "Unsupported file type. Upload a PDF, DOCX, ODT, RTF, HTML, TXT or MD file."}, status_code=415)
    if not file_bytes:
        return JSONResponse({"error": "No file content detected"}, status_code=400)
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        return JSONResponse(
            {"error": f"File too large: limit is {MAX_UPLOAD_BYTES // (1024 * 1024)} MB"},
            status_code=413,
        )

    parsed = DocumentParser.extract_text_from_bytes(file_bytes, filename=filename)
    parsed["doc_type"] = doc_type

    if not parsed.get("success"):
        return JSONResponse(parsed, status_code=422)

    # "What the parser sees": readability findings for the same file. The text is already in
    # parsed["text"], so the duplicate copy inside the readability result is dropped.
    try:
        readability = analyze_parse_readability(file_bytes, filename=filename, extracted=parsed)
        readability.pop("extracted", None)
        parsed["readability"] = readability
    except Exception as e:  # the check is advisory; never fail the parse because of it
        logging.getLogger(__name__).warning("Readability check failed: %s", e)
        parsed["readability"] = None

    return JSONResponse(parsed)


MAX_COVERAGE_CHARS = 200_000  # per text field; keeps the keyword check bounded


async def keyword_coverage(request: Request) -> JSONResponse:
    """Explainable keyword coverage: which JD requirements the resume shows, and where."""
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    resume_text = str(body.get("resume_text") or "")
    jd_text = str(body.get("jd_text") or "")
    if not resume_text.strip() or not jd_text.strip():
        return JSONResponse({"error": "resume_text and jd_text are required"}, status_code=400)
    if len(resume_text) > MAX_COVERAGE_CHARS or len(jd_text) > MAX_COVERAGE_CHARS:
        return JSONResponse({"error": "Text too long for the keyword check"}, status_code=413)

    return JSONResponse(analyze_keyword_coverage(resume_text, jd_text))


async def bullet_review(request: Request) -> JSONResponse:
    """
    Phase C bullet review: deterministic checks on each experience bullet, interview probes from
    the keyword gaps (when jd_text is given), and Gemini rewrites when a key is set. Rewrites that
    add facts not in the bullet are rejected by the evidence guard.
    """
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    resume_text = str(body.get("resume_text") or "")
    jd_text = str(body.get("jd_text") or "")
    if not resume_text.strip():
        return JSONResponse({"error": "resume_text is required"}, status_code=400)
    if len(resume_text) > MAX_COVERAGE_CHARS or len(jd_text) > MAX_COVERAGE_CHARS:
        return JSONResponse({"error": "Text too long for the bullet review"}, status_code=413)

    coverage = analyze_keyword_coverage(resume_text, jd_text) if jd_text.strip() else None
    rewriter = None
    if GLOBAL_ORCHESTRATOR.api_key and body.get("rewrite", True):
        from agents.bullet_rewriter import BulletRewriterAgent
        rewriter = BulletRewriterAgent(api_key=GLOBAL_ORCHESTRATOR.api_key)
    return JSONResponse(review_bullets(resume_text, rewriter=rewriter, keyword_coverage=coverage))


async def content_score(request: Request) -> JSONResponse:
    """
    Rule-based score of the resume's content, shown apart from parse readability and fit. With a
    Gemini key the top improvements also get worded advice, which never changes the score.
    """
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err

    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    resume_text = str(body.get("resume_text") or "")
    jd_text = str(body.get("jd_text") or "")
    if not resume_text.strip():
        return JSONResponse({"error": "resume_text is required"}, status_code=400)
    if len(resume_text) > MAX_COVERAGE_CHARS or len(jd_text) > MAX_COVERAGE_CHARS:
        return JSONResponse({"error": "Text too long for the content score"}, status_code=413)

    report = score_content(resume_text, jd_text)
    if GLOBAL_ORCHESTRATOR.api_key and body.get("advice", True):
        coach = ContentCoachAgent(api_key=GLOBAL_ORCHESTRATOR.api_key)
        await run_in_threadpool(add_advice, report, coach, resume_text, jd_text)
    return JSONResponse(report)


async def delete_session_route(request: Request) -> JSONResponse:
    """Deletes one saved session: database rows, the session file, and nothing else."""
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err
    sess_id = request.path_params.get("session_id", "")
    try:
        result = data_retention.delete_session(sess_id)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    if not result["deleted"]:
        return JSONResponse({"error": "Session not found"}, status_code=404)
    if GLOBAL_ORCHESTRATOR.session_id == sess_id:
        GLOBAL_ORCHESTRATOR.state = {}
    return JSONResponse({"status": "success", **result})


async def delete_all_data(request: Request) -> JSONResponse:
    """Deletes every saved session, session file and cached AI response. Needs a typed confirmation."""
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err
    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    if body.get("confirm") != "DELETE ALL":
        return JSONResponse({"error": 'Send {"confirm": "DELETE ALL"} to delete all saved data.'}, status_code=400)
    result = data_retention.delete_all()
    GLOBAL_ORCHESTRATOR.state = {}
    return JSONResponse({"status": "success", **result})


async def retention_settings(request: Request) -> JSONResponse:
    """GET returns the retention period and what it would delete now. POST {days} saves it."""
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err
    if request.method == "POST":
        try:
            body = await read_json_body(request)
        except RequestBodyError as e:
            return e.response
        try:
            data_retention.set_retention_days(body.get("days"))
        except (TypeError, ValueError, OverflowError) as e:
            return JSONResponse({"error": str(e)}, status_code=400)
    setting = data_retention.get_retention()
    preview = data_retention.preview_purge(setting["days"]) if setting["days"] > 0 else None
    return JSONResponse({**setting, "would_delete_now": preview["older_than_cutoff"] if preview else 0,
                         "total_sessions": preview["total_sessions"] if preview else None})


async def export_bundle_route(request: Request) -> JSONResponse:
    """Zip of per-session JSON and dossier PDF. Contact details and raw source text are left out by default."""
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err
    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    ids = body.get("session_ids")
    if ids is None:
        ids = [s["session_id"] for s in DatabaseManager.list_sessions(limit=export_bundle.MAX_SESSIONS)]
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        return JSONResponse({"error": "session_ids must be a list of strings"}, status_code=400)
    redact = body.get("redact_contact", True) is not False
    include_source = body.get("include_source") is True
    try:
        zip_bytes, report = export_bundle.build_bundle(ids, redact_contact=redact, include_source=include_source,
                                                       include_pdf=body.get("include_pdf", True) is not False)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    audit("bundle_exported", sessions=report["count"], contact_removed=redact, source_included=include_source)
    return JSONResponse({"status": "success", "filename": "InterviewIQ_export.zip",
                         "zip_base64": base64.b64encode(zip_bytes).decode("ascii"), **report})


async def webhook_settings(request: Request) -> JSONResponse:
    """GET shows whether a webhook is set (host only). POST {url, secret} saves it; empty url clears it."""
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err
    if request.method == "POST":
        try:
            body = await read_json_body(request)
        except RequestBodyError as e:
            return e.response
        bad = wrong_type(body, str, "url", "secret")
        if bad:
            return bad
        try:
            return JSONResponse(webhook.save_settings(str(body.get("url") or "").strip(),
                                                      body.get("secret") if "secret" in body else None))
        except webhook.WebhookError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
    return JSONResponse(webhook.get_settings())


async def webhook_send(request: Request) -> JSONResponse:
    """Sends one session's export JSON to the configured webhook. Only ever runs on an explicit request."""
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err
    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    sess_id = str(body.get("session_id") or "")
    state = DatabaseManager.load_session_state(sess_id) if sess_id else None
    if not state:
        return JSONResponse({"error": "Session not found"}, status_code=404)
    doc = export_bundle.build_session_document(sess_id, state, redact_contact=body.get("redact_contact", True) is not False,
                                               include_source=body.get("include_source") is True)
    try:
        return JSONResponse({"status": "success", **webhook.send(doc, session_id=sess_id)})
    except webhook.WebhookError as e:
        return JSONResponse({"error": str(e)}, status_code=502)


async def rubric_pack(request: Request) -> JSONResponse:
    """Domain rubric pack suggested by the job description (finance, clinical research, corporate law)."""
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err
    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    jd_text = str(body.get("jd_text") or "")
    if not jd_text.strip():
        return JSONResponse({"error": "jd_text is required"}, status_code=400)
    if len(jd_text) > MAX_COVERAGE_CHARS:
        return JSONResponse({"error": "Text too long"}, status_code=413)
    return JSONResponse({"success": True, "pack": rubric_packs.detect_pack(jd_text)})


async def favicon(request: Request) -> Response:
    return Response(status_code=204)


# ----------------------------------------------------------------------
# Application Factory
# ----------------------------------------------------------------------

async def review_fit(request: Request) -> JSONResponse:
    """Re-judges the current candidate against an edited requirement list, with any verdict overrides."""
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err
    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    profile = GLOBAL_ORCHESTRATOR.state.get("profile")
    if not profile:
        return JSONResponse({"error": "Analyse a resume first."}, status_code=400)
    try:
        items = review_tools.clean_requirements(body.get("requirements"))
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    jd = GLOBAL_ORCHESTRATOR.state.get("jd_analysis") or {}
    fit = review_tools.review(profile, items, jd.get("role_title", ""), jd.get("company_name", ""))
    GLOBAL_ORCHESTRATOR.state["fit_report"] = GLOBAL_ORCHESTRATOR.state["fit_data"] = fit
    SessionManager.save_session(GLOBAL_ORCHESTRATOR.session_id, GLOBAL_ORCHESTRATOR.state)
    audit("fit_reviewed", session_id=GLOBAL_ORCHESTRATOR.session_id,
          overrides=sum(bool(i["override"]) for i in items))
    return JSONResponse({"status": "success", "fit_report": fit})


async def compare_sessions(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err
    try:
        body = await read_json_body(request)
    except RequestBodyError as e:
        return e.response
    ids = body.get("session_ids")
    if not isinstance(ids, list) or not 2 <= len(ids) <= 6 or not all(isinstance(i, str) for i in ids):
        return JSONResponse({"error": "Choose 2 to 6 saved candidates."}, status_code=400)
    states = [DatabaseManager.load_session_state(i) for i in ids]
    if not all(states):
        return JSONResponse({"error": "A chosen session was not found."}, status_code=404)
    return JSONResponse({"status": "success", **review_tools.compare(states)})


async def export_docx(request: Request) -> JSONResponse:
    auth_err = verify_bearer_auth(request)
    if auth_err:
        return auth_err
    profile = GLOBAL_ORCHESTRATOR.state.get("profile")
    if not profile:
        return JSONResponse({"error": "Analyse a resume first."}, status_code=400)
    data = review_tools.resume_docx(profile)
    return JSONResponse({"status": "success", "filename": "InterviewIQ_resume.docx",
                         "docx_base64": base64.b64encode(data).decode("ascii")})


routes = [
    Route("/favicon.ico", favicon, methods=["GET"]),
    Route("/health", health_check, methods=["GET"]),
    Route("/api/auth/validate-key", validate_api_key, methods=["POST"]),
    Route("/api/telemetry", get_telemetry, methods=["GET"]),
    Route("/api/pipeline/onboard", run_onboarding, methods=["POST"]),
    Route("/api/pipeline/fit-analysis", run_fit_analysis, methods=["POST"]),
    Route("/api/pipeline/question-bank", run_question_bank, methods=["POST"]),
    Route("/api/pipeline/online-test", run_online_test, methods=["POST"]),
    Route("/api/pipeline/score-test", score_online_test, methods=["POST"]),
    Route("/api/pipeline/feedback", run_feedback, methods=["POST"]),
    Route("/api/pipeline/curriculum", run_curriculum, methods=["POST"]),
    Route("/api/curriculum/toggle-task", toggle_curriculum_task, methods=["POST"]),
    Route("/api/voice/transcribe", transcribe_voice, methods=["POST"]),
    Route("/api/voice/analyze", analyze_voice_text, methods=["POST"]),
    Route("/api/semantic/similarity", semantic_similarity, methods=["POST"]),
    Route("/api/export/pdf", export_pdf, methods=["POST"]),
    Route("/api/parse/document", parse_document, methods=["POST"]),
    Route("/api/analysis/keyword-coverage", keyword_coverage, methods=["POST"]),
    Route("/api/analysis/bullet-review", bullet_review, methods=["POST"]),
    Route("/api/analysis/content-score", content_score, methods=["POST"]),
    Route("/api/sessions", list_sessions, methods=["GET"]),
    Route("/api/sessions/{session_id}", load_session, methods=["GET"]),
    Route("/api/sessions/{session_id}", delete_session_route, methods=["DELETE"]),
    Route("/api/data/delete-all", delete_all_data, methods=["POST"]),
    Route("/api/export/bundle", export_bundle_route, methods=["POST"]),
    Route("/api/export/docx", export_docx, methods=["POST"]),
    Route("/api/analysis/review", review_fit, methods=["POST"]),
    Route("/api/sessions-compare", compare_sessions, methods=["POST"]),
    Route("/api/settings/webhook", webhook_settings, methods=["GET", "POST"]),
    Route("/api/webhook/send", webhook_send, methods=["POST"]),
    Route("/api/analysis/rubric-pack", rubric_pack, methods=["POST"]),
    Route("/api/settings/retention", retention_settings, methods=["GET", "POST"]),
]

dist_path = os.path.join(project_root, "frontend", "dist")


async def serve_index(request: Request) -> Response:
    """
    Serves the single-page UI. In token mode the bearer token is injected into the page so the
    same-origin UI can authenticate its API calls; in dev mode nothing is injected.
    """
    index_path = os.path.join(dist_path, "index.html")
    with open(index_path, "r", encoding="utf-8") as fh:
        html = fh.read()
    if EXPECTED_BEARER_TOKEN:
        inject = f"<script>window.IQ_API_TOKEN = {json.dumps(EXPECTED_BEARER_TOKEN)};</script>"
        html = html.replace("<head>", "<head>\n  " + inject, 1)
    return Response(html, media_type="text/html", headers={"Cache-Control": "no-store"})


API_ROUTES = [r for r in routes if isinstance(r, Route) and r.path.startswith("/api/")]


async def api_fallback(request: Request) -> JSONResponse:
    """
    Unmatched /api/ requests. Without this, a GET to a POST-only route fell through to the static
    file mount and returned an HTML 404 instead of 405 Method Not Allowed.
    """
    path = request.url.path
    for route in API_ROUTES:
        if route.path_regex.match(path):
            allowed = sorted(m for m in (route.methods or set()) if m != "HEAD")
            return JSONResponse({"error": f"Method {request.method} not allowed for {route.path}"},
                                status_code=405, headers={"Allow": ", ".join(allowed)})
    return JSONResponse({"error": f"Unknown API route: {path}"}, status_code=404)


routes.append(Route("/api/{rest:path}", api_fallback,
                    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]))

if os.path.exists(dist_path):
    routes.append(Route("/", serve_index, methods=["GET"]))
    routes.append(Route("/index.html", serve_index, methods=["GET"]))
    routes.append(Mount("/", app=StaticFiles(directory=dist_path, html=True)))

# Only the desktop shell and local browser tabs may call the sidecar. A wildcard
# origin would let any website the user visits read saved candidate sessions.
LOCAL_ORIGIN_REGEX = r"^(https?://(localhost|127\.0\.0\.1)(:\d+)?|wails://wails|http://wails\.localhost(:\d+)?)$"

LOCAL_HOST_NAMES = {"127.0.0.1", "localhost", "wails.localhost", "[::1]"}


class LocalCallerMiddleware:
    """Refuses requests addressed to another host name, or API calls from another site.

    CORS only stops a page from reading a reply. A DNS name pointed at 127.0.0.1 is
    "same origin" to the browser and could read the token from the served page, and a
    plain form-style POST from any site still reaches the handler.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = {k.lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            host = headers.get(b"host", "")
            name = host.rsplit(":", 1)[0] if not host.endswith("]") else host
            origin = headers.get(b"origin")
            if (host and name.lower() not in LOCAL_HOST_NAMES) or (
                    origin and scope["path"].startswith("/api/")
                    and not re.match(LOCAL_ORIGIN_REGEX, origin)):
                await JSONResponse({"error": "This service only answers local requests."},
                                   status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


middleware = [
    Middleware(LocalCallerMiddleware),
    Middleware(
        CORSMiddleware,
        allow_origin_regex=LOCAL_ORIGIN_REGEX,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
]

app = Starlette(debug=False, routes=routes, middleware=middleware)


def run_server(host: str = "127.0.0.1", port: int = 8000, token: Optional[str] = None) -> None:
    """Launches the Uvicorn ASGI server."""
    global EXPECTED_BEARER_TOKEN
    EXPECTED_BEARER_TOKEN = token
    logger.info("Starting InterviewIQ Sidecar on %s:%d (Token Auth: %s)", host, port, bool(token))
    outcome = data_retention.run_startup_retention()
    if outcome.get("purged"):
        logger.info("Retention: removed %s saved session(s) older than %s days", outcome["purged"], outcome["days"])

    import uvicorn
    uvicorn.run(app, host=host, port=port, log_level="info")


def main(argv=None) -> None:
    """Command-line entry point (python -m sidecar.server, and the packaged sidecar.exe)."""
    parser = argparse.ArgumentParser(description="InterviewIQ DirectML Sidecar")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on")
    parser.add_argument("--token", default=None,
                        help="Bearer token. Prefer the INTERVIEWIQ_TOKEN environment variable: argv is visible to other processes.")
    parser.add_argument("--parent-pid", type=int, default=None,
                        help="Exit when this process ends (the desktop app that started the engine).")
    args = parser.parse_args(argv)
    if args.parent_pid:
        from sidecar.parent_watch import watch
        watch(args.parent_pid)

    token = args.token or os.environ.get("INTERVIEWIQ_TOKEN") or None
    run_server(host=args.host, port=args.port, token=token)


if __name__ == "__main__":
    main()
