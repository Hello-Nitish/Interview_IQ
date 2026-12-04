# InterviewIQ — End-to-End Test Report (2026-12-04)

**Scope:** full pass using the `/sop` → `/testing` workflow: unit regression, sidecar API (auth, errors, injection, limits), browser UAT on the shipped UI, and non-functional checks.
**Method:** sidecar run on port 8765 with a scratch database (`INTERVIEWIQ_DB_PATH`) and scratch sessions folder, so `data/interviewiq.db` was not touched. Test sidecar stopped afterwards. Nothing committed. No code was changed; this report records findings only.

## 0. Fix status (same day, after the fix pass)

| ID | Status | What changed |
|---|---|---|
| H1 | Fixed | Loading a preset clears all analysis state; it no longer seeds answers, flags, scores, curriculum or feedback (`populateBenchmarkPreview` → `clearAnalysisState`). A new exam resets answers and results. |
| H2 | Fixed | The UI builds the score payload keyed by `question_id` in one place (`buildScorePayload`). Verified: all-correct answers score 30/30; the browser run scored 1/30 for one correct and one wrong answer. |
| H3 | Fixed | `flatten_question_bank` adds a `questions` list (categorised, with `situation`) after company-intel enrichment. Verified: 20 cards shown; badge "20 Qs". |
| H4 | Fixed | Static fit-card claims, the 92% culture score, the "High (Level 3)" tag and the 82/88/92/70% scorecard bars are now placeholders. Composite no longer falls back to 78 when there is no exam. |
| H5 | Fixed | "Instant Demo" loads the sample for the selected preset and calls `runFullPipeline()`. It writes no scores, answers or verdicts. Tooltip now says what it does. |
| H6 | Fixed (parser) | Root cause was two regexes that backtrack quadratically on long single lines: the email pattern and the metric pattern (`resume_reviewer.py`). Both are bounded. Timings at 200k characters: all adversarial patterns under 0.7 s; 2 MB single line 0.71 s (was over 120 s). A JSON body size cap is **not** added yet. |

**Found while verifying (new, fixed):** the exam renderer called `.map` on `options`, but the API returns an object keyed by letter. The active question card threw and stayed empty, so the real exam had never displayed. Fixed in `renderActiveMcqCard`.

**Also found and fixed:** the metric regex in `agents/resume_reviewer.py` held a literal backspace byte where `k\b` was intended (uncommitted edit from this session). Fixed, and a regression test now scans project sources for control bytes.

**Verification:** unit suite 163/163 OK (151 before, plus 12 new in `tests/test_uat_regression.py` R16–R21). Browser: fresh load shows no seeded state; Instant Demo runs the real pipeline; exam renders real questions; submit scores the answers given.

**Not fixed (not in the high list):** M1 (malformed JSON → 500), M2 (wrong company profile), M3 (any file type accepted), M4 (blank PDF reports success), M5 (mobile layout), L1–L5. A JSON body size cap for H6 is also still open.

## 1. Result summary

| Area | Result |
|---|---|
| Unit and regression suite (`unittest discover`) | **151 / 151 OK**, exit 0 |
| Auth (bearer token) | Pass |
| Path traversal / static mount | Pass |
| CORS | Pass |
| Upload size cap and missing field | Pass |
| DOCX table reading order | Pass |
| Offline failsafe pipeline (onboard, fit, question bank, online test) | Returns 200 with `is_failsafe` flags |
| Exam scoring | **Fail** (off-by-one answer keys) |
| Question Bank display | **Fail** (0 questions shown on every real run) |
| Exam state on load | **Fail** (30 fabricated answers and a fabricated 26/30 result pre-set) |
| Malformed JSON handling | **Fail** (500 instead of 400) |
| Large single-line input | **Fail** (quadratic time, sidecar blocked) |
| Mobile 375 px layout | **Fail** (sidebar not collapsed; content squeezed) |

**Overall: not ready to demo to a candidate or recruiter.** The most serious problems are that the exam and the scores show results the user never produced, and that the scoring itself is wrong.

## 2. Defects

Severity: **High** = wrong results or fabricated data shown to a user, or a service outage. **Medium** = incorrect behaviour with a workaround or limited blast radius. **Low** = cosmetic or inconsistent response.

### High

**H1. Exam is pre-answered with fabricated answers and a fabricated result on every page load.**
- Cause: `loadCurrentPreset`/`populateBenchmarkPreview("dist_sys")` runs at startup (`frontend/dist/index.html` ~1510). It sets `appState.userAnswers` to a fixed pattern (`BBBBABBB…`), flags questions 4 and 19, and sets `appState.testResults` to `score 26, percentage 87`.
- Effect: the 30-MCQ screen shows "30/30 Answered · 2 Flagged" before the candidate answers anything. Real pipeline runs replace the questions but keep these answers and results.
- Observed: `Object.values(appState.userAnswers).join("")` → `BBBBABBBBBBABBBBBBBABBBBBBBABB`.

**H2. Exam scoring is off by one.**
- The UI stores answers under 0-based indices (`userAnswers[qIdx]`). `agents/online_test_agent.py::score_test` (lines ~217–227) looks them up by `question_id`, which runs 1–30.
- Effect: every answer is compared with the neighbouring question.
- Evidence: the browser's real payload (`test_questions` + `user_answers`) scored **9/30 (30%)**. The same answers keyed by 1-based ids scored **27/30 (90%)** on a known set. Aligned by index, the browser's answers should score **10/30**.

**H3. Question Bank shows zero questions on every real run.**
- `frontend/dist/index.html` reads `appState.questionBank.questions` (lines ~2394, ~2612, ~2620). `agents/question_bank.py` never produces a `questions` key. It returns `topic_checklist`, `resume_based_questions`, `technical_questions`, `conceptual_questions`, `problem_solving_questions`, `behavioral_questions` (34 items in the sample run).
- Effect: Step 3 shows "0 Qs" and empty tabs; the badge also reads "0 Qs".
- Confirmed in the browser after a real "Run Full Pipeline".

**H4. Hardcoded figures appear as real results.**
- Sidebar badges "88% Fit", "26/30", "87% Hire", "100% Ready" are written by `applyRoleBenchmark`/`populateBenchmarkPreview` (~2051–2055, ~2334–2338). They show on a fresh load before any analysis.
- "Culture & Values Fit: 92% Match / High Corporate Synergy" is static HTML (~855–864). The real `culture_fit` payload has no `culture_fit_score`, so the code keeps the static 92%.

**H5. "⚡ Instant Demo" fabricates a complete assessment without saying so.**
- Buttons at lines ~597 and ~785 and command-palette item (~1492) run `runInstantDemoPipeline` (~2073). It fills the exam, scores 26/30, and presents a "Senior L5 Ready" verdict. The button tooltip says "benchmark data" and does not say the results are simulated.

**H6. Sidecar denial of service via one long line of input.**
- Onboarding time grows quadratically with the length of a single line: 20k chars 0.6 s; 50k chars 3.5 s; 100k chars 14 s; a 2 MB single-line resume did not finish in over 120 s. The process stayed alive but stopped answering `/health`, and recovered only after a restart.
- The same 2 MB split into lines finished in 0.86 s, so this is specific to very long lines.
- JSON request bodies have no size cap (only `/api/parse/document` has the 10 MB limit).
- Likely area: per-line processing in `utils/heuristic_extractors.py` or the resume parsing path. Not yet profiled.

### Medium

**M1. Malformed JSON returns HTTP 500.** Every route that calls `await request.json()` without a guard (`onboard`, `fit-analysis`, `question-bank`, `online-test`, `export/pdf`, `auth/validate-key`) returns 500 with a `JSONDecodeError` traceback in the log. Should be 400.

**M2. Company intelligence matches the wrong company.** "GlobalTech Consulting & Digital Solutions" returns the **McKinsey & Company** profile. Keyword or substring match in `agents/company_intel_agent.py` is the likely cause; not yet traced.

**M3. Uploads accept any file type.** `.exe` is accepted and parsed as plain text (HTTP 200, `file_type: .exe`). Only size and presence are checked.

**M4. Blank or scanned PDF reports success.** `blank_scan.pdf` returns `success: true` with empty text. The UI can then feed empty text into the pipeline without warning. (Known as O4; the failure mode is silent, not a generic error.)

**M5. Mobile layout at 375 px is broken.** The sidebar stays open and takes about 36% of the width (about 135 px). The main column is left with about 230 px, the step heading wraps badly, and content is clipped on the right. JS finds **19 interactive elements under 44 px**, which conflicts with the WCAG 2.5.5 claim in the project docs.

### Low

**L1. Export with no analysis returns a blank PDF.** `POST /api/export/pdf` with `{}` returns 200 and a 3.5 KB PDF with no candidate content, instead of 400.

**L2. Curriculum toggle reports success for an unknown task.** `/api/curriculum/toggle-task` with a bogus id returns `status: success` while the inner `progress.success` is `false`.

**L3. Wrong HTTP method returns 404, not 405.** Known as O7; still open.

**L4. Benchmark label not synced to the analysed role.** After an APM JD is analysed, the top bar still reads "Senior Distributed Systems Engineer (L5)".

**L5. Offline readiness score uses an invented formula.** The fit payload's `readiness` (e.g. 67.0) is `40 + 0.45 × match`. Known as an open item; still present.

## 3. What passed

- Unit and regression suite: **151 / 151**, exit code 0.
- Auth: no token → 401; wrong token → 403; valid token → 200. The token is injected into the served page only.
- Path traversal (`/../`, `%2e%2e`, `..%2f`) → 404. Unknown static file → 404.
- CORS: `https://evil.example` gets no `Access-Control-Allow-Origin`; `http://localhost:5173` is allowed.
- Upload: 10 MB+ file → 413; missing file field → 400; DOCX table order is correct (table between paragraphs keeps position).
- Onboarding, fit, question bank and online test return 200 on sample data in the offline path, with `is_failsafe` set. Fit technical match 60% = 3 of 5 mandatory, consistent with the invariant.
- Scoring with an empty payload → score 0 with the expected verdict.
- Sessions: list returns saved sessions; load by id → 200; missing id → 404.
- Keyboard: Ctrl+B collapses and restores the sidebar; Ctrl+K opens the command palette; Escape closes it.
- Feedback without state → 400 with a clear message.

## 4. Not covered in this pass

- Clicking answers and submitting the exam in the UI (H1 pre-fills the state, so the UI path could not be tested cleanly). The scoring endpoint was tested directly instead.
- Voice simulator, curriculum checkbox persistence through the UI, PDF download through the UI (downloads need explicit approval; the API route was tested instead), drag-and-drop dropzone.
- Any run with a real Gemini key (all runs used the offline path).
- Go/Wails shell (token injection via `ExecJS`) and the React scaffold (`frontend/src`); the Go toolchain is still unverified.
- Performance (CWV) re-measurement and load/stress testing with k6.

## 5. Environment notes

- Port 8000 is held by an unrelated program (`gtm_scout_sidecar`, PID 5180). Left running and untouched. The project sidecar was run on 8765.
- The project sidecar was started with `--token` and scratch `INTERVIEWIQ_DB_PATH` / `INTERVIEWIQ_SESSIONS_DIR`. The real `data/interviewiq.db` (1,598 sessions, per the earlier status) was not modified.

## 6. Recommended order of fixes

1. H2 and H3 (scoring and question bank) — wrong results and an empty step.
2. H1 and H4 and H5 (fabricated state and figures) — remove the load-time seeding; label demo results or remove the demo from user-facing buttons. **Needs your decision** (same as open item O3).
3. H6 (DoS) — cap input line length or add a JSON body limit, and move heavy parsing off the event loop.
4. M1, M3, M4 — error codes, file-type allow-list, empty-text warning.
5. M5 — mobile sidebar collapse and touch targets.
6. M2 and the Low items.
