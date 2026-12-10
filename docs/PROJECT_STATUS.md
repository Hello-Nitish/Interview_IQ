# 🚀 Project Status & Knowledge Transfer — InterviewIQ

**Last Updated**: 2026-12-10
**Branch / Commit**: `feat/e2e-high-fixes` (2026-12-10 work included). No pull request yet; `main` @ `96b7da7`
**Rollback Checkpoints**: `ckpt/pre-parser-rebuild` → `e52076c` (before the completion pass); `ckpt/pre-sop-cleanup` → `d69e3bb` (before the 2026-12-06 cleanup)
**Environment**: Development (Windows 11). Release builds exist: `python scripts/build_sidecar.py` then `wails build -nsis` (installer, unsigned) or `wails build` (app plus `sidecar/` folder, zippable).

---

## 1. System Architecture & Active State
- **Core Stack**: Go + Wails v2 desktop shell → Python sidecar (Starlette/Uvicorn, CPU fallback for DirectML) → multi-agent Gemini pipeline with an offline failsafe. SQLite persistence. Shipped UI: vanilla JS in `frontend/dist/index.html`, with a compiled stylesheet and bundled fonts in `frontend/dist/assets` (no CDN).
- **Desktop shell**: the Wails window loads the UI **through a reverse proxy to the sidecar** (`internal/sidecar/proxy.go`), so the page is same-origin with the API and gets the sidecar's token. The shell starts `build/bin/sidecar/sidecar.exe` when it sits beside the app, else the project's Python. A packaged app keeps data in `%LOCALAPPDATA%\InterviewIQ`; a source run keeps using `data/`.
- **Key modules (new or rebuilt, 2026-12-08/09)**:
  - `utils/pdf_text.py`, `utils/document_parser.py`, `utils/ocr.py`: layout-aware PDF parsing (columns, tables, letter spacing, spacing in ems, per-page quality score with fallback engines), optional OCR, DOCX text boxes, headers, footers, list bullets.
  - `utils/keyword_coverage.py`, `utils/skill_terms.py`: explainable keyword report; sentence requirements are checked term by term (found / partial / missing).
  - `utils/bullet_review.py`, `agents/bullet_rewriter.py`: rule-based bullet checks, evidence guard for AI rewrites, interview probes from the gaps.
  - `utils/data_retention.py`, `utils/audit_log.py`: delete one session, delete all, retention period, append-only audit log (metadata only).
  - `utils/export_bundle.py`, `utils/webhook.py`, `utils/rubric_packs.py` with `data/rubrics/*.json`.
  - `frontend/dist/assets/live-audio.js`: live level, pitch and pause measurements (pure functions, tested in Node).
  - `frontend/vanilla/`: stylesheet build, and `audit-html-sinks.cjs` (checks every HTML sink).
- **Added 2026-12-10**:
  - `utils/content_score.py`, `agents/content_coach.py`: weighted content score with the top three improvements; optional guarded Gemini advice.
  - `utils/recruiter_checks.py`: nine personal-detail flags, never scored. `utils/parse_readability.py` also flags a flattened skills grid.
  - `frontend/dist/assets/voice-capture.js`, `pcm-worklet.js`: 16 kHz WAV capture, chunks cut at pauses, near-live transcript. `POST /api/voice/analyze`.
  - Resume-checker study (kept on the owner's computer, not in the repository); adoption table in `docs/ATS_RESEARCH_AND_NEXT_PHASE.md` section 8.
- **Skills used**: `/sop`, `/testing`, `/project-kt`.

## 2. Verified Test Baselines (The Iron Law Proof)
All lines re-measured on 2026-12-10 except the parser corpus (2026-12-09). The CI steps were run locally on Windows with Python 3.11; the dependencies also resolve for Linux 3.11 and 3.12, where the tests have not been run.
- **Python**: `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"` → `Ran 408 tests`, `OK` (exit 0). Includes 15 Hypothesis property tests (skipped if `hypothesis` is absent).
- **Go**: `go vet ./...` clean, `gofmt -l .` empty, `go test ./... -count=1`: `ok interviewiq`, `ok interviewiq/internal/sidecar` (18 passing tests).
- **Static checks**: pyflakes clean (apart from deliberate `_isolation` imports), `bandit -ll` clean, `pip-audit` on `requirements.lock` clean, HTML sink audit clean (25 sinks), stylesheet rebuild produces no diff, `node --check` passes on the inline script and `live-audio.js`.
- **Parser corpus** (`docs/PARSER_EVAL.md`, 12 synthetic layouts): files passing every check went from 1 to 7 of 12; two-column Skills section 0% → 100%; word recall on LaTeX-style PDFs 20% → 98–100%; letter-spaced headings found; scans read with OCR.
- **Packaged build**: an offline journey through the rebuilt `sidecar.exe` (parse, analysis, 30 questions, scoring, feedback, curriculum, both PDFs, export bundle, voice, delete) passed on single-sentence clips; the portable zip (130 MB), extracted to a temporary folder, started and ran its own sidecar.
- **Browser**: instant demo, full pipeline, 30-question exam (keyboard answering, Ctrl+K, Esc), scoring, curriculum ticks surviving a full reload, fit and dossier PDF and zip downloads, drag-and-drop of a PDF and a DOCX, 375 px mobile drawer, 1024 px layout.
- **Voice, 2026-12-10**: in the browser with a synthetic speech clip as the microphone, consent off sent nothing; consent on showed the first sentence while still recording, and Google heard one word wrong ("built" as "bought"). A real microphone was not used.
- **Installer** (NSIS 3.13, 99 MB, per user): silent install into a temporary folder, app and sidecar started, uninstall removed shortcuts, registry entry and installed files and kept a planted file and the user data. The interactive wizard pages were not clicked through.
- **Not run**: live Gemini calls (no key; every run used the offline path), CI on GitHub (no pull request or push to `main` yet), the packaged app's microphone permission prompt, a second machine without the developer tools.

## 3. Active Invariants (DO NOT BREAK)
- Composite = 0.45 × Fit + 0.55 × Test; Technical Match = (Matched / Total Mandatory) × 100. "Fit" is the technical match everywhere: the screen, the saved report and the PDF (decided 2026-12-10).
- Gemini pacer ≤ 12 RPM; two-tier SHA-256 cache.
- `/health` stays unauthenticated; every other `/api/*` route requires the bearer token when one is set.
- `/api/auth/validate-key` and `/api/voice/transcribe` require `consent: true`. Without a key, and with transcription off, resume and audio stay on the computer unless the user sends them (webhook).
- A failed transcription returns no transcript and no metrics. Never substitute placeholder text.
- Nothing is deleted automatically until the user has saved a retention period. Deleting everything needs the typed confirmation `DELETE ALL`.
- Every HTML sink escapes its data; `node frontend/vanilla/audit-html-sinks.cjs` must stay clean. Rebuild the stylesheet after changing classes (`cd frontend/vanilla && npm run build`); a test fails on a stale one.
- The vanilla UI is canonical. The React scaffold builds to `frontend/build-react`, never `frontend/dist`.
- AI rewrites must pass `guard_rewrite` (no new numbers, names or skills).
- Contact details and raw source text are left out of exports by default.
- Do not touch `data/` or `.env`. Commit only when asked.

## 4. Current Work in Progress & Blockers
- **In progress**: nothing.
- **Decided on 2026-12-10** (delegated by the owner):
  - "Fit" in the composite is the technical match. The offline readiness estimate stays a separate, labelled figure in the fit report.
  - Privacy notice: wording updated to say interview answers go to Gemini when a key is used, and adopted.
  - Rubric packs stay, shown in the app as drafts, until a practitioner reviews them.
  - Old saved sessions (`data/interviewiq.db`) are left as they are. Nothing was deleted; Settings offers retention and "delete all".
- **Needs the owner**:
  1. Submit the pull request into `main`; CI runs only on a pull request or `main`.
  2. Signing the app and installer needs a code-signing certificate.
  3. A Gemini key, real resumes and a second machine for real-world testing.
- **Known limits**: transcription uses Google's free web speech endpoint (no service guarantee), which returns one utterance per request and can miss a sentence (chunks are cut at pauses and the UI says when a part is missing); the Gemini path is untested here; OCR can misread text; the corpus is synthetic.

## 5. Next Immediate Actionable Tasks
1. [ ] Open the pull request and fix whatever the first CI run finds.
2. [ ] Put 20–30 anonymised real resumes in a git-ignored folder with a `truth.json` and run `python scripts/eval_parser.py --dir <folder>`.
3. [ ] Test with a real Gemini key: onboarding, rewrites (guard rejection rate), key validation with consent.
4. [ ] Unzip the portable build on a machine without Python; check the window and the microphone prompt.
5. [ ] Code signing; click through the installer wizard once on a second machine.
6. [ ] Practitioner review of the three rubric packs.

**Where to resume**
1. Run the Python suite (Section 2). Expect `Ran 408 tests` and `OK`.
2. `launch.bat` for the browser app, or `python scripts/build_sidecar.py` then `wails build` for the desktop app.
3. Start with Section 5, item 1.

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
| **Phase 26 (new)** | Input Trust & ATS Analysis (Phases A–E) | ✅ Completed (2026-12-09) | A: layout-aware PDF parser, OCR, DOCX text boxes (`utils/pdf_text.py`). B: term-level keyword matching. C: bullet review with evidence guard. D: labelled parser corpus, properties. E: delete, retention, consent |
| **Phase 27** | Desktop Architecture (Go + Wails + Python DirectML sidecar) | ✅ Built and run (2026-12-09) | Window served through a sidecar reverse proxy; packaged sidecar (PyInstaller, 330 MB); data in `%LOCALAPPDATA%\InterviewIQ`. Not signed; no installer |
| **Phase 28** | Live voice delivery metrics | ✅ Local metrics done | Level waveform, pitch, pauses, delivery summary; near-live transcription with consent (2026-12-10). No WebRTC, no emotion claims |
| **Phase 29** | Recruiter dispatch | 🔁 Replaced | Standard export bundle (JSON + PDF zip) and an optional, signed, user-triggered webhook. No Greenhouse, Lever or Workday connector |
| **Phase 30** | Go + Wails + Python Migration | ✅ Completed | Desktop migration; legacy cleanup; `launch.bat` |
| **Phase 31** | White Corporate UI/UX & Automations | ✅ Completed | Sidebar and header chrome, role presets, dynamic weighting, ICS and email briefing, question search |
| **Phase 32** | Visual Alignment & Geometry Remediation | ✅ Completed | Header collisions, breadcrumb squeeze, sidebar width, matrix stacking, option prefix fix |
| **Phase 33** | Functional & Non-Functional Test Matrix (`/sop`) | ✅ Completed (2026-11-22) | `tests/test_functional_matrix.py`, `tests/test_non_functional.py`; 12 functional areas; latency, concurrency, handle hygiene, SQL-injection checks; orchestrator and sidecar fixes |
| **Phase 34** | PDF & DOCX Document Ingestion | ✅ Completed (2026-11-22) | `utils/document_parser.py`, `POST /api/parse/document`, resume and JD dropzones |
| **Phase 35** | Emil Kowalski Motion System | ✅ Completed (2026-11-22) | Easing tokens, step and modal motion, `prefers-reduced-motion` guard |
| **Phase 36** | Performance & Dead-Code Optimization (`/sop`) | ✅ Completed (2026-11-23) | Removed `utils/pdf_parser.py` and unused imports; added snapshot indexes; 115/115 tests |
| **Backlog** | LoRA / PEFT domain adapters | 🔁 Replaced | Domain rubric packs (finance, clinical research, corporate law): reviewed JSON, drafts that need practitioner review |

*Phase numbers 33–36 were assigned in the 2026-12-04 KT update. The commits are listed in Section "Recent Commits" below.*
| **Phase 37** | SOP testing & cleanup pass (2026-12-06) | ✅ Completed | Ten defect groups fixed with regression tests; dead code removed; sidecar token via env; Go startup deadlock fixed (`3fa42bc`) |
| **Phase 38** | Completion pass (2026-12-08 to 2026-12-09) | ✅ Completed | Nine stages, see Appendix B and `docs/PRODUCTION_READINESS_REPORT.md` §0 |

## Appendix B. Commits since the 2026-12-06 cleanup (`3fa42bc`)

| Commit | Date | Summary |
|---|---|---|
| `e52076c` | 2026-12-08 | docs: refresh project status and KT log for the 2026-12-06 cleanup |
| `226a492` | 2026-12-08 | feat(parser): layout-aware PDF extraction, OCR for scans, fuller DOCX reading |
| `56de447` | 2026-12-08 | chore: mark PDF, DOCX and image files as binary in .gitattributes |
| `b7e6d42` | 2026-12-08 | fix(ui): compile Tailwind and bundle fonts so the app works offline (O6, B7) |
| `dadf649` | 2026-12-08 | fix: restore curriculum on session load, escape PDF text, add question bank to dossier |
| `e776c57` | 2026-12-08 | fix: split JD title lines, keep years in keyword labels, return 405 for wrong methods |
| `9986313` | 2026-12-08 | fix: label estimated scores, stop invented PDF defaults, check HTTP errors, opt-in key storage |
| `5d65ab4` | 2026-12-08 | feat(security): append-only audit log for auth failures and key validation (S10) |
| `2ca6db7` | 2026-12-08 | fix(security): audit every HTML sink and escape four unescaped values (S6) |
| `e9fb302` | 2026-12-08 | fix: mobile drawer and touch targets, term-level keyword matching, untruncated skill count |
| `49cd768` | 2026-12-09 | ci: rebuild pipeline with pinned deps, Go on Windows, UI checks and security scans |
| `0932fe1` | 2026-12-09 | feat: Phase C bullet review with an evidence guard on AI rewrites |
| `ecb54ad` | 2026-12-09 | test: Hypothesis property tests, and two bugs they found |
| `e008844` | 2026-12-09 | feat: Phase E data handling: delete, retention, privacy notice and consent |
| `08d16ae` | 2026-12-09 | feat: Phase 28 live delivery metrics in the voice simulator |
| `d564c65` | 2026-12-09 | feat: export bundle, optional webhook and domain rubric packs |
| `624438f` | 2026-12-09 | fix(desktop): serve the window through the sidecar, package the sidecar, stop empty sessions |
