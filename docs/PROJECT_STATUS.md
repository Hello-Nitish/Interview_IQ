# 🚀 Project Status & Knowledge Transfer — InterviewIQ

**Last Updated**: 2026-12-07T12:56:14Z
**Branch / Commit**: `feat/e2e-high-fixes` @ `3fa42bc` (6 commits ahead of `origin/feat/e2e-high-fixes`, not pushed; `main` @ `96b7da7`)
**Rollback Checkpoint**: `ckpt/pre-sop-cleanup` → `d69e3bb` (state before the SOP cleanup commit `3fa42bc`). Restore with `/version-control rollback`.
**Environment**: Development (Windows 11; start with `launch.bat`)

---

## 1. System Architecture & Active State
- **Core Stack**: Go + Wails v2 desktop shell → Python sidecar (Starlette/Uvicorn, DirectML probe with CPU fallback) → multi-agent Gemini pipeline. SQLite (WAL) persistence. Shipped UI is vanilla JS in `frontend/dist/index.html`, served by the sidecar.
- **Active Orchestration / Skills Used**: `/sop` (cleanup pass 2026-12-06), `/testing`, `/project-kt`.
- **Key Modules**:
  - `sidecar/server.py`: routes under `/api/*`; bearer auth from `INTERVIEWIQ_TOKEN` (or `--token`); 4 MB JSON body cap (413); document allow-list PDF, DOCX, TXT, MD (415 otherwise).
  - `utils/database.py`: SQLite persistence. Curriculum checklist ids are `task_<dayIndex>_<taskIndex>` and are validated against the stored plan.
  - `agents/company_intel_agent.py`: curated profiles for Amazon, Google, McKinsey, Goldman Sachs and Microsoft, matched only by each firm's own whole-word names. Other firms are synthesised.
  - `utils/heuristic_extractors.py`: deterministic section splitting and resume/JD extraction.
  - `utils/parse_readability.py`: deterministic parse-readability check for uploaded resumes.
  - `internal/sidecar/manager.go`, `client.go`: sidecar process manager (bounded startup wait, token passed by environment) and HTTP client.
  - `app.go`: Wails bindings. `SelectResumeFile` is used by the React scaffold.
  - `frontend/src`: React scaffold. Not built or run in this environment; not re-verified.

## 2. Verified Test Baselines (The Iron Law Proof)
- **Python suite**: `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"` → `Ran 222 tests in 8.266s`, `OK` (exit 0), measured 2026-12-06 on commit `3fa42bc`. `requirements.txt` was edited after this run; `pip install --dry-run` resolves it. The suite was not re-run after that edit.
- **Go**: `go vet ./...` exit 0. `go test ./... -count=1`: `ok interviewiq` (2 tests) and `ok interviewiq/internal/sidecar` (8 tests).
- **Inline UI script**: `node --check` passes.
- **Lint**: pyflakes reports one kept finding: `utils/pdf_exporter.py:199`, `question_bank` assigned and never used.
- **Launcher**: the token-generation line was run in isolation and gives a 32-character value. The full `launch.bat` was not run end to end.

## 3. Active Invariants (DO NOT BREAK)
- Composite = 0.45 × Fit + 0.55 × Test. Technical Match = (Matched / Total Mandatory) × 100.
- Gemini pacer ≤ 12 RPM; two-tier SHA-256 cache.
- `/health` stays unauthenticated: `launch.bat` and the Go manager probe it. Every other `/api/*` route requires the bearer token when one is configured.
- The vanilla UI (`frontend/dist/index.html`) stays canonical. `frontend/vite.config.ts` builds into `frontend/dist` with `emptyOutDir: true`, which would delete the shipped UI. Do not run that build until its output folder is moved.
- Do not touch `data/` or `.env`. Both are git-ignored.
- Commit only when asked. Commit messages end with the `Co-Authored-By` line used in this project.

## 4. Current Work in Progress & Blockers
- **In progress**: none. The 2026-12-06 SOP testing and cleanup pass is complete and committed as `3fa42bc`. The working tree is clean.
- **Not pushed**: 6 commits exist only locally on `feat/e2e-high-fixes`.
- **Open decisions**:
  1. Demo fallback in `frontend/dist/index.html` shows a fixed candidate when the sidecar is unreachable. Policy not decided.
  2. `data/interviewiq.db` holds 1,598 sessions, many from test runs. Not purged; deletion needs the user's approval.
  3. Whether and when to push the branch.
- **Resolved since the 2026-12-04 status**: frontend ownership. The vanilla UI stays canonical, per the user's instruction.

## 5. Next Immediate Actionable Tasks
1. [ ] Decide the demo-fallback policy (Section 4, item 1).
2. [ ] Browser-test the flows not yet covered: 30-MCQ exam, curriculum checklist persistence, PDF export, Ctrl+K and Ctrl+B, 390 px layout, dropzone.
3. [ ] Restore saved curriculum checkmarks on session reload. No route returns `checked_items` to the UI, so checks disappear after a restore. Found during the 2026-12-06 review; not fixed.
4. [ ] Check the PDF dossier. `utils/pdf_exporter.py:199` builds `question_bank` but never uses it. Confirm whether a question-bank section is missing from the dossier.
5. [ ] Re-check the open items in `docs/PRODUCTION_READINESS_REPORT.md` against `3fa42bc`. S1, S4, S5 and S7 were addressed in that commit; the rest have not been re-checked.
6. [ ] Re-verify the ATS plan (`docs/ATS_RESEARCH_AND_NEXT_PHASE.md`) before starting its remaining items: scanned-PDF detection, layout checks, bullet rewrites, labelled evaluation set, retention and delete.

**Where to resume**
1. Run the Python suite command in Section 2. Expect `Ran 222 tests` and `OK`.
2. Launch with `launch.bat` in the project root.
3. Start with task 1 (decision) and task 2 (browser tests).

---

## Appendix A. Phase Matrix (carried forward from the 2026-12-04 status, updated)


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
| **Phase 26 (new)** | Input Trust & ATS Analysis (Phases A–E) | 🔄 **In progress** | Parse-readability check, parser preview UI, keyword coverage report (commits `9121aab`, `f97b18e`, `39a3a0c`, `a7e3275`). Remaining items per `docs/ATS_RESEARCH_AND_NEXT_PHASE.md`; not re-verified against the plan |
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
| **Phase 37** | SOP testing & cleanup pass (2026-12-06) | ✅ Completed | Ten defect groups fixed with regression tests; dead code removed; sidecar token via env; Go startup deadlock fixed (`3fa42bc`) |

## Appendix B. Recent Commits (since `429ace9`)

| Commit | Date | Summary |
|---|---|---|
| `3fa42bc` | 2026-12-06 | SOP cleanup: sidecar auth and body caps, curriculum checklist validation, company matching, Go startup fix, dead-code removal, regression tests |
| `d69e3bb` | 2026-12-06 | Production readiness report |
| `a7e3275` | 2026-12-05 | Keep all-caps skill lines in keyword coverage |
| `39a3a0c` | 2026-12-05 | Explainable keyword coverage report |
| `f97b18e` | 2026-12-05 | Parse check and extracted text for uploaded resumes |
| `9121aab` | 2026-12-05 | Deterministic parse-readability check for resumes |
| `96b7da7` | 2026-12-04 | Fix six high-severity E2E defects and commit pending work (base of this branch; on `main`) |
