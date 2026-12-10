# InterviewIQ — Knowledge Transfer (KT) Guide

**Last KT Update:** 2026-12-04 (rewritten for the desktop stack and the Claude Code workflow)
**Current Commit:** `429ace9` on `main` (in sync with `origin/main`)
**Architecture:** Go + Wails v2 shell → Python sidecar (Starlette/Uvicorn on `127.0.0.1:8000`) → multi-agent Gemini pipeline + SQLite
**Frontend Shipped Today:** `frontend/dist/index.html` (vanilla JS single-page app, Tailwind, served by the sidecar)
**Test Suite:** 115 of 115 passing (`unittest discover`, measured 4.9 s on 2026-12-04)
**Scoring Invariants (unchanged):** Composite = 0.45 × Fit + 0.55 × Test; Technical Match = (Matched Mandatory / Total Mandatory) × 100

> **Read first:** Section 9 (Next Phase) and Section 10 (Open Blockers). The frontend ownership question in Section 10 must be settled before frontend work starts. The LMS (LTI) phase was dropped on 2026-12-04.

---

## 1. Mission
InterviewIQ is a placement-preparation platform for MBA Digital Transformation candidates. It compares a resume with a job description (JD) and runs the candidate through a multi-agent assessment: structural fit, a checklist-driven question bank, a timed 30-question MCQ exam, a voice interview simulator, a unified readiness score, and a 7-day micro-curriculum. Output is a corporate PDF dossier.

**Tagline:** *"Don't Practice Questions. Experience the Assessment."*

---

## 2. Architecture

### 2.1 Runtime Layers
| Layer | Location | Role |
|---|---|---|
| Desktop shell | `main.go`, `app.go`, `wails.json` | Wails v2 window; embeds `frontend/dist` via `//go:embed all:frontend/dist` |
| Sidecar supervisor (Go) | `internal/sidecar/manager.go`, `client.go` | Starts/stops the Python process, creates a per-run bearer token, polls `/health`, typed HTTP client |
| Sidecar API (Python) | `sidecar/server.py` | Starlette routes, bearer auth, static mount of `frontend/dist` at `/` |
| Hardware probe | `sidecar/directml/engine.py` | Probes DirectX 12 adapters, falls back to CPU |
| Embeddings / STT helpers | `sidecar/directml/embeddings.py`, `whisper_stt.py` | Semantic similarity; WPM, filler density, STAR alignment |
| Agents & orchestration | `agents/`, `orchestrator/orchestrator.py` | Pipeline logic (Section 3) |
| Persistence & utilities | `utils/database.py`, `utils/gemini_client.py`, `utils/api_quota_manager.py`, `utils/gemini_cache.py`, `utils/document_parser.py`, `utils/pdf_exporter.py`, `utils/speech_*.py`, `utils/domain_vocabulary.py`, `utils/curriculum_resources.py`, `utils/quality_controller.py` | Cross-cutting services |
| Shipped UI | `frontend/dist/index.html` | Vanilla JS SPA used by the sidecar and by `launch.bat` |
| React UI (scaffold) | `frontend/src/**`, `frontend/vite.config.ts` | React 18 + TypeScript + Tailwind; **not built or verified in the current environment** (no `node_modules`) — see Section 10 |

### 2.2 Sidecar API Surface (`sidecar/server.py`)
- `GET /health`, `GET /api/telemetry`, `GET /favicon.ico` (204 with SVG data-URI fallback)
- `POST /api/auth/validate-key` — live key probe
- `POST /api/pipeline/onboard`, `/fit-analysis`, `/question-bank`, `/online-test`, `/score-test`, `/feedback`, `/curriculum`
- `POST /api/curriculum/toggle-task`
- `POST /api/voice/transcribe` (WAV, needs `consent: true`), `POST /api/voice/analyze`, `POST /api/analysis/content-score`, `POST /api/semantic/similarity`
- `POST /api/export/pdf`
- `POST /api/parse/document` — PDF / DOCX / plain text to extracted text (base64 Data URL or multipart)
- `GET /api/sessions`, `GET /api/sessions/{session_id}`
- `Mount("/")` — serves `frontend/dist`

All `/api/*` routes require the bearer token issued by the Go supervisor.

### 2.3 Launch Paths
- **Double-click (primary):** `launch.bat` kills orphan processes on port 8000, starts `python -m sidecar.server --port 8000` minimized, polls `/health`, then opens Microsoft Edge (or Chrome) in `--app=http://127.0.0.1:8000` mode.
- **Wails desktop build (alternate):** `wails dev` / `wails build` run `main.go`, which embeds `frontend/dist`. Because the embedded assets are the same folder the React build writes to, this path is coupled to the frontend ownership issue in Section 10.

---

## 3. Multi-Agent Pipeline

Each agent extends `BaseAgent` (`agents/base_agent.py`), which provides a 6-stage resilient JSON parser (markdown fence stripping, outer `{…}` / `[…]` extraction, repair passes) and deterministic failsafe generators (`_generate_failsafe_resume`, `_generate_failsafe_jd`, `_generate_failsafe_fit`) so an upstream API outage never blocks a demo.

| Agent | File | Responsibility |
|---|---|---|
| Resume Reviewer | `agents/resume_reviewer.py` | Bio, education, skills, projects, experience, challenge areas |
| JD Analyzer | `agents/jd_analyzer.py` | Mandatory vs preferred skills, platforms, domain competencies, weights |
| Fit Analyzer | `agents/fit_analyzer.py` | Technical match, experience tier (`<3y 4pts`, `3–5y 6pts`, `5–8y 8pts`, `8y+ 10pts`), 4-column requirements matrix, decision engine (`STRONG HIRE`, `SHORTLIST`, `CONDITIONAL`, `REJECT`) |
| Question Bank | `agents/question_bank.py` | 100% topic checklist tagged `Gap` / `Claimed` / `Untested`; 5 question dimensions; 2.5× re-weighting on weak topics |
| Online Test | `agents/online_test_agent.py` | 30-MCQ timed exam; deterministic option shuffle; dual-key schema (`question` and `question_text`); `score_test` accepts list or dict |
| Feedback | `agents/feedback_agent.py` | Unified readiness matrix; `HIGH PRIORITY` dual-weakness flags; 45/55 composite; 48-hour roadmap |
| Micro-Curriculum | `agents/micro_curriculum_agent.py` | 7-day plan from `utils/curriculum_resources.py` (35+ topics, free resources only) |
| Company Intel | `agents/company_intel_agent.py` | Leadership principles / rubrics for Amazon, Google, McKinsey, Goldman Sachs, Microsoft |
| Voice Interviewer | `agents/voice_interview_agent.py` | Turn-by-turn mock interview; accepts `str` or `dict` challenge items |

**Orchestrator** (`orchestrator/orchestrator.py`): `process_onboarding(resume_text, jd_text, stage_callback=None, mode="complete")` runs either:
- `strategic_only` — Strategic Fit & Question Bank alone (5 stages, ~10–15 s); on-demand test calibration later.
- `complete` — full pipeline including the 30-MCQ pre-calibration (6 stages, ~35–45 s).

Step-by-step methods used by the sidecar: `ingest_data`, `run_resume_review`, `run_jd_analysis`, `run_fit_analysis`, `generate_question_bank`, `run_feedback`, `generate_micro_curriculum`, plus `generate_online_test`, `submit_online_test`, `finalize_readiness_report`, `trigger_next_round`, and `set_api_key`.

**Quality controller** (`utils/quality_controller.py`): `MultiAgentQualityController` audits each sub-agent deliverable (completeness, specificity, matrix depth, question quality, option validity, roadmap viability) and returns quality badges for the UI.

---

## 4. Gemini Integration, Rate Pacing and Caching

- **Models:** `DEFAULT_MODEL_CASCADE` in `utils/gemini_client.py` (line ~26) is the source of truth. Tier 1 is Flash, Tier 2 is Lite, Tier 3 is Pro. Do not copy the list into docs; read the constant.
- **Discovery:** `genai.list_models()` filters to models that support `generateContent`, keeps cascade order, and appends any extra discovered models.
- **Failover:** 404 (retired model) → thread-safe session blacklist (`_BLACKLISTED_MODELS`, `_blacklist_lock`). 429 → on the first attempt, wait if the server's retry delay is ≤ 8 s, otherwise fail over. 500/502/503/504, `ConnectionError`, `RemoteDisconnected` → bounded retry then cascade.
- **Pacer:** `utils/api_quota_manager.py` reserves timestamps under a lock and sleeps outside it (`MIN_CALL_INTERVAL_SEC = 2.0`, ≤ 12 RPM).
- **Cache:** `utils/gemini_cache.py` — L1 RAM LRU + L2 SQLite `api_response_cache`, keyed by SHA-256 of normalized prompt and parameters. Repeat calls cost 0 tokens.
- **Key policy:** user-supplied key only. No key is hardcoded, written to `.env`, or stored on disk by the app. Validation is a live probe (`/api/auth/validate-key`).

---

## 5. Document Ingestion (PDF and DOCX)

- `utils/document_parser.py` — `DocumentParser.extract_text_from_bytes(file_bytes, filename)`.
  - PDF: `pdfplumber` → `pypdfium2` → `pdfminer` fallback chain.
  - DOCX: `python-docx`.
  - Plain text: encoding fallbacks.
  - Normalization: hyphenated line-wrap repair and whitespace collapse.
  - No disk writes. Uploads stay in memory.
- Resume and JD dropzones in the UI post to `/api/parse/document`; the extracted text then feeds the normal onboarding flow.

---

## 6. Persistence (`utils/database.py`)

- SQLite at `data/interviewiq.db`, WAL mode, `synchronous = NORMAL`, `timeout = 15.0`, foreign keys on.
- `get_connection()` is a `contextlib.contextmanager` that always closes the handle (fixes earlier handle leaks).
- Schema is created once per DB path (`_initialized_paths` guard).
- Tables: `users`, `sessions`, `fit_evaluations`, `test_attempts`, `readiness_reports`, `session_snapshots`, `api_response_cache`, `curriculum_plans`. The pruned Phase 25A/25B tables are not in the schema.
- Indexes on every child foreign key, plus `idx_snapshots_session` and `idx_snapshots_updated` (added 2026-11-23).
- Curriculum progress: `toggle_curriculum_task(session_id, day_number, task_id, completed)` with automatic day-completion calculation. The older 4-argument `update_curriculum_progress` call was the source of a silent persistence bug and is now fixed.
- All queries are parameterized (`?`). A non-functional test checks SQL-injection defense.

---

## 7. PDF Dossier (`utils/pdf_exporter.py`)

- ReportLab vector export via `PDFDossierExporter.generate_dossier_pdf` and `generate_fit_report_pdf`.
- State lookup uses fallback chains: `resume_data` or `profile`, `jd_data` or `jd_analysis`, `fit_data` or `fit_report`. Every lookup is guarded with `(state.get(x) or {})`.
- Export via `POST /api/export/pdf`. Latency SLA: under 800 ms (non-functional test).

---

## 8. Voice, Timer and Proctoring (Shipped UI)

- **Speech-to-text and TTS:** browser-native Web Speech API and `speechSynthesis`. No paid speech API.
- **Server-side helpers:** `sidecar/directml/whisper_stt.py` (WPM, fillers, STAR); `utils/speech_analytics.py` (disfluencies, TTR, STAR order, active vs passive voice); `utils/domain_vocabulary.py` (120+ business and tech terms with phonetic repair).
- **Exam timer:** 30-minute countdown. Proctoring uses `document.visibilitychange` (the earlier `window.blur` handler produced false positives when candidates clicked options). Auto-submit at 00:00.
- **Option shuffle:** deterministic per session. The stripping rule `opt.replace(/^[A-D]\)\s*/i, "")` removes duplicate letter prefixes.

---

## 9. Design System and Motion

- **Theme:** white corporate enterprise palette. Canvas `#F8FAFC`, cards `#FFFFFF`, hairline borders `#E2E8F0`, ink `#0F172A`, sapphire `#1E40AF` / `#2563EB`. Typography: Inter for UI, JetBrains Mono for numerals and telemetry (tabular figures).
- **Layout:** left corporate sidebar (`w-72`, `Ctrl+B` toggle) with the six-stage workflow and saved sessions; top utility header with breadcrumb, a telemetry chip (`DirectML (GPU)` or `CPU Engine`) and export menu; command palette (`Ctrl+K`).
- **Motion (Emil Kowalski principles, commit `0baceca`):** `--ease-out: cubic-bezier(0.23,1,0.32,1)`, `--ease-in-out`, `--ease-spring`; durations ≤ 250 ms; only `transform` and `opacity` are animated; `prefers-reduced-motion` guard. Keyframes include `stepPageEnter`, `modalScaleIn`, `checkPop`, `tilePulse`.
- **Accessibility target:** WCAG 2.5.5 touch targets (≥ 44 px) and WCAG AAA text contrast on the white theme.

---

## 9a. Update 2026-12-09 (read this first; sections 5 and 10 below are older)

The phases in section 10.2 are complete. Section 5 describes the old parser: `utils/pdf_text.py` now does the PDF work (see `docs/PARSER_EVAL.md`). Current state, the 368-test baseline, invariants and open decisions are in `docs/PROJECT_STATUS.md`; what changed is in `docs/PROJECT_LOG.md` (entry 2026-12-08 to 2026-12-09); launch status is in `docs/PRODUCTION_READINESS_REPORT.md` section 0.

New API routes: `POST /api/analysis/bullet-review`, `/api/analysis/rubric-pack`, `/api/export/bundle`, `/api/webhook/send`, `/api/data/delete-all`; `GET`/`POST /api/settings/retention`, `/api/settings/webhook`; `DELETE /api/sessions/{id}`. Unknown or wrong-method `/api/*` requests return JSON 404 or 405.

Desktop: the window is served through a reverse proxy to the sidecar (`internal/sidecar/proxy.go`); the old note that the UI could set its own token on DOM ready no longer applies. Build: `python scripts/build_sidecar.py`, then `wails build`.

## 10. Next Phase, Open Blockers and Where to Start

### 10.1 Open Blockers (resolve before the next phase)
1. **Two frontends share one output folder.** `frontend/vite.config.ts` sets `build.outDir = 'dist'` with `emptyOutDir: true`. Running `npm run build` in `frontend/` would delete the shipped `frontend/dist/index.html` that the sidecar and `launch.bat` serve, and `main.go` embeds the same folder. **Decision needed:** keep the vanilla `dist/index.html` as the canonical UI until the React port reaches parity (recommended), or move the React build to its own folder and update `main.go` and `vite.config.ts`.
2. **React frontend is unverified here.** `frontend/node_modules` is absent, so `frontend/src` has not been built or tested in this environment. `tests/test_desktop_wails_stack.py` checks file presence and config only.
3. **Legacy Streamlit files are gone from the working tree.** Session #28 deleted them, and no `archive/` folder exists. Recover them from git history (`9503e49` and earlier) if needed. Older KT text that says they were archived in `archive/streamlit_legacy/` is out of date.
4. **DOCX reading order (defect O1): fixed 2026-12-04.** `utils/document_parser.py::_extract_docx` now walks the body in document order. Regression tests: `TestR15DocxReadingOrder`.
5. **Offline demo fallback (defect O3, medium).** `frontend/dist/index.html` still shows a fixed demo candidate when the sidecar is unreachable. Decision needed: show an error state, or keep demo data clearly labelled.
6. **Token mode, Go shell side.** The sidecar injects `window.IQ_API_TOKEN` and the UI sends it. The Wails shell still needs to set the same value on DOM ready. Go toolchain not verified in this environment.

### 10.2 Next Phase: Input Trust and ATS Analysis (Phases A–E)
**Status:** Planned. Not started. Full research, gap analysis and plan: `docs/ATS_RESEARCH_AND_NEXT_PHASE.md`.

**Note on the dropped phase:** the earlier LMS integration plan (LTI 1.3, Canvas / Moodle / Blackboard) was dropped on 2026-12-04. InterviewIQ is an unofficial student-built application and the user decided against institutional LMS integration. No LTI code was written.

**Goal:** make the uploaded document and the analysis trustworthy first, then add explainable keyword analysis and qualitative review.

**Work items (in order):**
1. **Phase A, input trust:** DOCX reading order is done (blocker 4); still to do: show a "what the parser sees" preview after upload; detect scanned PDFs with no text layer; add layout risk checks (multi-column, tables, header-only content).
2. **Phase B, keyword analysis:** curated synonym and variant table for skills and degrees (with light stemming); keyword coverage report that cites where each keyword was found; keep the 0.45/0.55 composite and the technical-match formula unchanged.
3. **Phase C, qualitative review:** deterministic bullet checks (measurable outcome, action verb) before LLM suggestions; every rewrite must cite its source bullet; interview probes tied to the coverage gaps.
4. **Phase D, measurement:** a labelled set of 20–30 anonymised resumes and JDs; report section, skill, degree and name accuracy per release; property tests if the user approves the dev dependency.
5. **Phase E, data handling:** retention setting and delete-session action for stored resumes and JDs. Encryption at rest is a separate decision.

**Done when:** DOCX fixture tests pass, the parser preview is visible in the UI, the coverage report is shown next to the fit score, and the labelled-set metrics are recorded. All existing tests must still pass (151 at the time of writing). Scoring tests must not change.

### 10.3 Later Phases (unchanged scope)
- **Phase 28:** Real-time WebRTC audio with live sentiment waveforms. The React `AudioRecorder.tsx` canvas is a possible starting point, but it is not wired to the shipped UI.
- **Phase 29:** ATS webhooks (Greenhouse, Lever, Workday) and batch PDF dispatch.
- **Backlog (unnumbered):** LoRA/PEFT domain adapters (quantitative finance, clinical research, corporate law rubrics).

### 10.4 Where to Start (for the next developer or AI session)
1. Read `docs/PROJECT_STATUS.md` (current state) and Section 10.1 above.
2. Confirm the environment: `.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"`. Expect 151 OK.
3. Launch: double-click `launch.bat` in the project root.
4. Ask the user for the blocker 10.1.1 decision (frontend ownership), then start Phase A of 10.2.

---

## 11. Development Workflow and Tooling

- **Tooling change:** the project was previously developed in an Antigravity AI pair-programming setup. Development now runs in **Claude Code** (Anthropic's CLI and the Claude desktop app's Code tab). Older log entries that name Antigravity are kept as written, for history.
- **Skills used in logs:** `/sop` (phased test, optimize, and release process), `/designer` (UI/UX direction), `/browser` (design research), `/multi-agent-basic` (parallel subagent audits), `/testing`, `/security`.
- **Verification rule:** every session must end with the test suite run and its output recorded (the "Iron Law" gate).
- **Git:** `main` tracks `origin/main` on `Hello-Nitish/Interview_IQ`. Secrets must never be committed. History was rewritten once (soft reset to `9503e49`) to remove a leaked key.
- **Documentation rule:** every change updates `docs/` (`.md`), and `scripts/build_docs_and_docx.py` regenerates the `.docx` files.

---

## 12. Security and Privacy
- No API key, GCP credential, or candidate PII is in the code, git history, or docs (checked 2026-11-22; this rewrite added no secrets).
- `.env` is git-ignored. `.env.example` holds placeholders only (`GEMINI_MODEL=gemini-2.5-flash`).
- Sidecar auth: per-run bearer token from the Go supervisor. All `/api/*` routes are protected.
- Uploaded resumes and JDs are parsed in memory. Nothing is written to disk.
- Developer attribution appears in the UI and README: "Developed by your frd Nitish and Jeevana".

---

## 13. Known Documentation Debt
- `docs/PROJECT_LOG.md` has duplicate session numbers (#10, #13, #26, #28 each appear more than once). Entries are kept as written; the newest entries are at the bottom.
- The older pre-desktop KT sections (Streamlit gatekeeper, `st.stop()`, `frontend/components/*.html`) were replaced in this rewrite. Those details live in `PROJECT_LOG.md` history.
- Test counts in older logs (41, 66, 79, 87, 108, 111) are historical. The current count is 115.
