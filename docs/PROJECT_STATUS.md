# InterviewIQ — Project Status Tracker

**Last Updated:** 2026-12-04
**Branch / Commit:** `main` @ `429ace9` (in sync with `origin/main`)
**Stack:** Go + Wails v2 shell → Python sidecar (Starlette/Uvicorn, DirectML probe with CPU fallback) → multi-agent Gemini pipeline + SQLite
**Shipped UI:** `frontend/dist/index.html` (vanilla JS SPA served by the sidecar; launched by `launch.bat`)
**Tests:** 115 of 115 passing (`unittest discover`, 4.9 s, measured 2026-12-04)
**Scoring Invariants (unchanged):** Composite = 0.45 × Fit + 0.55 × Test; Technical Match = (Matched / Total Mandatory) × 100
**Active Blockers:** One decision needed on frontend ownership (see below). No other blockers.

---

## Complete Phase Matrix

| Phase | Description | Status | Deliverables |
|---|---|---|---|
| **Phase 0** | Ideation, Requirements & Business Case | ✅ Complete | Business case, problem statement, value proposition |
| **Phase 1** | Project Setup & Infrastructure | ✅ Complete | Directory structure, configs, utils, test framework |
| **Phase 2** | Resume Reviewer Agent | ✅ Verified | `agents/resume_reviewer.py` + failsafe |
| **Phase 3** | JD Analyzer Agent | ✅ Verified | `agents/jd_analyzer.py` + failsafe |
| **Phase 4** | Fit Analysis Module | ✅ Verified | `agents/fit_analyzer.py` (match, tiers, matrix, decision engine) |
| **Phase 5** | Question Bank Agent | ✅ Verified | `agents/question_bank.py` (5 dimensions + failsafe) |
| **Phase 6** | AI Interviewer (adaptive core) | 🗄️ Archived | `agents/interviewer.py` removed in Session #9 |
| **Phase 7** | Evaluation & Scoring Agent | 🗄️ Archived | `agents/evaluator.py` removed in Session #9 |
| **Phase 8** | Feedback Agent | ✅ Verified | `agents/feedback_agent.py` (48-hour roadmap, 45/55 composite) |
| **Phase 9** | Central Orchestrator | ✅ Verified | `orchestrator/orchestrator.py` (stage callbacks, modes, failsafes) |
| **Phase 10** | Frontend (Streamlit prototype) | 🗄️ Retired | Replaced by the desktop stack in Phase 27. Streamlit files removed in Session #28 |
| **Phase 11** | Launcher, Sample Data & Docs | ✅ Complete | `launch.bat`, `data/samples/`, `README.md`, `/docs` |
| **Phase 12** | API Resilience & Model Cascade | ✅ Verified | `utils/gemini_client.py` (cascade, discovery, blacklist, 429/5xx handling) |
| **Phase 13** | Institutional Metrics & Decision Dashboard | ✅ Verified | Match dial, experience tiers, requirements matrix, decision engine |
| **Phase 14** | Reference Report & Executive Light UI | ✅ Verified | 4-column matrix, 6-part Step 2 report |
| **Phase 15** | Scored Online Test & Retest Loop | ✅ Verified | 30-MCQ test, auto-scoring, unified readiness, Round 2+ retest |
| **Phase 16** | High-Contrast UI & Quiz Bug Fixes | ✅ Verified | Schema normalization, scoped widget keys |
| **Phase 17** | Exam Timer & Anti-Cheating Proctor | ✅ Verified | 30-minute timer, visibility tracking, auto-submit, option shuffle |
| **Phase 18** | Corporate PDF Dossier Engine | ✅ Verified | `utils/pdf_exporter.py` (ReportLab), `POST /api/export/pdf` |
| **Phase 19** | Voice Simulator (Google Local NLP) | ✅ Verified | Web Speech API + TTS, `utils/speech_analytics.py`, `agents/voice_interview_agent.py` |
| **Phase 20** | Cohort Analytics & Gap Heatmaps | 🗄️ Pruned | Removed to focus on the candidate journey |
| **Phase 21** | Company Intelligence RAG | ✅ Verified | `agents/company_intel_agent.py` (Amazon, Google, McKinsey, GS, Microsoft) |
| **Phase 22** | Relational Database | ✅ Verified | `utils/database.py` (SQLite, WAL, foreign keys, indexes) |
| **Phase 23** | Containerization & Deployment | 🗄️ Retired | Docker and Streamlit Cloud files removed in Session #28 |
| **Phase 24** | Quota Efficiency & Key Gate | ✅ Verified | `utils/api_quota_manager.py` (pacer ≤ 12 RPM), `utils/gemini_cache.py` (two-tier cache) |
| **Phase 25A** | Case Study Stress Interviewer | 🗄️ Pruned | Removed |
| **Phase 25B** | Compensation Negotiator | 🗄️ Pruned | Removed |
| **Phase 25C** | 7-Day Micro-Curriculum | ✅ Verified | `agents/micro_curriculum_agent.py`, `utils/curriculum_resources.py`, checklist persistence |
| **Phase 25D** | Output Quality Verification | ✅ Verified | `utils/quality_controller.py` |
| **Phase 25E** | Header Badge Removal & Disclaimer | ✅ Verified | Advisory disclaimer footer |
| **Phase 26** | University LMS Integration (LTI 1.3) | 🗄️ Dropped (2026-12-04) | Not pursued: InterviewIQ is an unofficial student-built application |
| **Phase 26 (new)** | Input Trust & ATS Analysis (Phases A–E) | 📋 **Next — Planned, not started** | See `docs/ATS_RESEARCH_AND_NEXT_PHASE.md` and KT Section 10.2 |
| **Phase 27** | Desktop Architecture (Go + Wails + Python DirectML sidecar) | ✅ Verified | `main.go`, `app.go`, `internal/sidecar/*`, `sidecar/`, React scaffold in `frontend/src` |
| **Phase 28** | Real-Time WebRTC Audio & Sentiment Waveforms | 📋 Planned | Full-duplex streaming, live vocal tone and pitch |
| **Phase 29** | Recruiter Dispatch & ATS Webhooks | 📋 Planned | Greenhouse, Lever, Workday; batch dossier dispatch |
| **Phase 30** | Go + Wails + Python Migration | ✅ Completed | Desktop migration; legacy cleanup; `launch.bat` |
| **Phase 31** | White Corporate UI/UX & Automations | ✅ Completed | Sidebar and header chrome, role presets, dynamic weighting, ICS and email briefing, question search |
| **Phase 32** | Visual Alignment & Geometry Remediation | ✅ Completed | Header collisions, breadcrumb squeeze, sidebar width, matrix stacking, option prefix fix |
| **Phase 33** | Functional & Non-Functional Test Matrix (`/sop`) | ✅ Completed (2026-11-22) | `tests/test_functional_matrix.py`, `tests/test_non_functional.py`; 12 functional areas; latency, concurrency, handle hygiene, SQL-injection checks; orchestrator and sidecar fixes |
| **Phase 34** | PDF & DOCX Document Ingestion | ✅ Completed (2026-11-22) | `utils/document_parser.py`, `POST /api/parse/document`, resume and JD dropzones |
| **Phase 35** | Emil Kowalski Motion System | ✅ Completed (2026-11-22) | Easing tokens, step and modal motion, `prefers-reduced-motion` guard |
| **Phase 36** | Performance & Dead-Code Optimization (`/sop`) | ✅ Completed (2026-11-23) | Removed `utils/pdf_parser.py` and unused imports; added snapshot indexes; 115/115 tests |
| **Backlog** | LoRA / PEFT domain adapters | 📋 Unscheduled | Quantitative finance, clinical research, corporate law rubrics |

*Phase numbers 33–36 were assigned in the 2026-12-04 KT update. The commits are listed in Section "Recent Commits" below.*

---

## Current Project Status
- **Engineering:** Desktop stack is the product. The sidecar serves the shipped UI and the full pipeline: onboarding (`strategic_only` or `complete`), fit report, question bank, 30-MCQ exam, voice simulator, unified readiness, 7-day curriculum, PDF dossier, and document upload (PDF, DOCX, text).
- **Testing:** 151 of 151 tests pass in about 7 s. Suites: functional matrix (17 cases), non-functional (7), sidecar API, agents, quota and cache, database, PDF, speech, timer and proctor, domain vocabulary, quality controller, micro-curriculum, company intel, integration, UAT journeys, desktop stack configuration, and the 2026-12-04 UAT regression file (`tests/test_uat_regression.py`, 34 tests: R1–R15).
- **UAT (2026-12-04):** 15 defects fixed and pinned by regression tests (see `docs/ATS_RESEARCH_AND_NEXT_PHASE.md` §4). Browser UAT covered candidate intake, the strategic fit panel and the XSS and token paths. Not yet browser-tested: 30-MCQ exam, curriculum persistence, PDF export, Ctrl+K and Ctrl+B, 390 px layout, dropzone.
- **Security:** no secrets in the repo. Key is user-supplied and held in memory. Sidecar requires a bearer token. Uploads are parsed in memory.
- **Design:** white corporate theme, Emil motion tokens, WCAG 2.5.5 touch targets, WCAG AAA text contrast.
- **API Quota:** free-tier safe. Pacer ≤ 12 RPM; two-tier SHA-256 cache.
- **Tooling:** development moved from Antigravity to **Claude Code** (see KT Section 11).

---

## Open Decisions and Blockers
1. **Frontend ownership (decision needed).** `frontend/vite.config.ts` writes the React build to `frontend/dist` with `emptyOutDir: true`. That folder also holds the shipped `index.html` and is embedded by `main.go`. Running the React build will delete the shipped UI. Recommended: keep the vanilla UI canonical until the React port reaches parity, or move the React build to its own folder.
2. **React scaffold unverified.** `frontend/node_modules` is absent. `frontend/src` has not been built or run in this environment.
3. **Streamlit legacy is not archived here.** Files were deleted in Session #28. Recover from git history if needed.

---

## Recent Commits (since the Session #31 entry)
| Commit | Date | Summary |
|---|---|---|
| `b008284` | 2026-11-22 | Functional and non-functional test matrix; orchestrator step methods; SQLite connection fix; PDF state fallbacks |
| `d608c85` | 2026-11-22 | Favicon route (204 + SVG data URI) |
| `cdaa1fe` | 2026-11-22 | PDF and DOCX ingestion for resume and JD |
| `0baceca` | 2026-11-22 | Emil Kowalski motion system across pages, sections, controls |
| `429ace9` | 2026-11-23 | Performance pass: dead code removed, unused imports purged, snapshot indexes added |

---

## Next Phase: Input Trust & ATS Analysis (Phase 26, replaces the dropped LMS phase)
**Goal:** make the uploaded document and its analysis trustworthy, then add explainable keyword analysis and qualitative review.

**Before starting, the user must decide:**
- Blocker 1 (frontend ownership) and blocker 5 (demo fallback data), per KT Section 10.1.

**Work items (Phases A–E):** DOCX reading order (done 2026-12-04); "what the parser sees" preview; scanned-PDF detection; layout risk checks; synonym table and keyword coverage report; deterministic bullet checks and source-cited rewrites; labelled evaluation set; retention and delete for stored resumes. Full plan in `docs/ATS_RESEARCH_AND_NEXT_PHASE.md` and KT Section 10.2.

**Done when:** DOCX fixture tests pass, the parser preview and coverage report are visible in the UI, labelled-set metrics are recorded, and all 151 existing tests still pass.

---

## Where to Resume (Instructions for the Next Session / Developer)
1. Read `docs/KT_DOCUMENT.md` Sections 10 and 11.
2. Verify tests:
   ```powershell
   .\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
   ```
   Expect `Ran 151 tests` and `OK`.
3. Launch the desktop app by double-clicking `launch.bat` in the project root.
4. Frontend ownership is decided: the vanilla UI (`frontend/dist/index.html`) stays canonical until the React port reaches parity. Start Phase A of the Input Trust plan.
