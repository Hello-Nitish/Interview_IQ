# InterviewIQ — Production Readiness Report

**Date:** 2026-12-06
**Branch / commit:** `feat/e2e-high-fixes` @ `a7e3275` (working tree clean)
**Automated tests:** 200 of 200 pass (`unittest discover`, 20 test files), measured 2026-12-06
**Overall verdict:** **Not ready for production launch.** The core pipeline and the new ingestion and analysis features work in tests and in one browser run, but there are open security gaps on the primary launch path, known open defects, an unverified desktop build, a dependency file that cannot run the sidecar on a clean install, and no privacy or retention controls.

Evidence sources: `docs/KT_DOCUMENT.md`, `docs/PROJECT_STATUS.md`, `docs/PROJECT_LOG.md`, `docs/E2E_TEST_REPORT_2026-12-04.md`, `docs/ATS_RESEARCH_AND_NEXT_PHASE.md`, `.github/workflows/ci.yml`, `requirements.txt`, `launch.bat`, `sidecar/server.py`, `frontend/dist/index.html`, and this session's browser test.

---

## 0.1 Update 2026-12-10 (release build)

**Verdict: ready for a pilot as a portable, unsigned Windows app; not yet for general launch.** CI steps pass locally (407 Python tests, Go vet and tests, sink audit, stylesheet, bandit, pip-audit with no known vulnerabilities). The packaged app passed an offline journey and starts from an extracted zip. The composite now uses the technical match everywhere, and the privacy notice covers interview answers. A per-user Windows installer (unsigned) was added and passed an install and uninstall test. Before general launch: a green CI run on GitHub, a live Gemini test, real-resume evaluation, a second-machine test, practitioner review of the rubric packs, and code signing.

## 0. Update 2026-12-09 (after the completion pass)

**Verdict now: ready for a controlled internal pilot; not yet for general launch.** The blockers below were worked through; what is left needs decisions or things this environment cannot do (listed last). Sections 1 to 9 are the 2026-12-06 report and are kept as written for the record.

| Item | Status 2026-12-09 | Evidence |
|---|---|---|
| B1 / S1 unauthenticated launcher | Closed (2026-12-06) | Per-launch token; verified 401, 403, 200 |
| B2 / S2 key in localStorage | Closed | Memory by default; "Remember" is opt-in; "Forget" removes it |
| B3 / S7 requirements | Closed | `requirements.txt`, `requirements.lock`, `requirements-dev.txt`, `requirements-ocr.txt`; `pip-audit` clean |
| B4 open E2E defects | Closed: M1, M2, M3, M4, M5, H6, L1 to L5, N2 to N6, O3 to O8 | Regression tests in `tests/test_regressions_*.py`; browser-checked at 375 and 1024 px |
| B5 / S11 privacy notice | Implemented; **wording needs your approval** | Settings notice, consent checkbox, server rejects a key without `consent: true` |
| B6 desktop build | Built and run; not signed, no installer | Window found to be broken and fixed (proxy); packaged sidecar and full package launched |
| B7 frontend ownership | Closed | React builds to `frontend/build-react`; a test guards it |
| B8 / S9 retention and delete | Implemented; **old data not purged** | Delete one, delete all, retention (opt-in), cascades, audit; purge needs your explicit yes |
| S4, S5 | Closed | Allow-list (415), body cap (413), malformed JSON (400) |
| S6 innerHTML audit | Closed | `audit-html-sinks.cjs`; 25 sinks; 4 unescaped values fixed |
| S8 secret scan | In CI (gitleaks); never run on GitHub | `ci.yml` |
| S10 audit log | Closed | `data/audit.log`, metadata only |
| Phases A to E | Done | Parser rebuilt; keyword terms; bullet review; corpus and properties; data handling |
| Phase 28 | Done, 2026-12-10 | Near-live transcription with consent; no WebRTC, no emotion claims. A voice bug found and fixed: the server returned a made-up transcript for browser audio |
| Reverse-engineering findings | Adopted, 2026-12-10 | Content score, recruiter checks, skills-table check; `ATS_RESEARCH_AND_NEXT_PHASE.md` section 8 |
| Phase 29 / LoRA | Replaced | Export bundle and webhook; draft rubric packs |

**Still open:** old-session purge (your yes and a backup); privacy wording; practitioner review of the rubric packs; which "Fit" feeds the composite (UI 40% vs feedback 43% in one run); first GitHub CI run; live Gemini test; real-resume evaluation; microphone prompt and a clean-machine test of the packaged app; code signing and installer.

---

## 1. Existing phases (status as of 2026-12-06)

| Phase | Description | Status | Evidence / gap |
|---|---|---|---|
| 0–1 | Business case, setup | Complete | `docs/BUSINESS_CASE.md` |
| 2–5 | Resume reviewer, JD analyzer, fit analyzer, question bank | Verified offline | Gemini path not exercised in this environment (no key used) |
| 6–7 | AI interviewer, evaluator | Archived | Removed in Session #9 |
| 8–9 | Feedback agent, orchestrator | Verified | Scoring invariants unchanged: composite = 0.45 × Fit + 0.55 × Test |
| 10 | Streamlit prototype | Retired | Files deleted in Session #28 |
| 11 | Launcher, samples, docs | Complete | `launch.bat` (see S1 below) |
| 12, 24 | API resilience, quota pacer, cache | Verified in unit tests | Real quota behaviour not measured against live Gemini |
| 13–19 | Dashboard, test, proctor, PDF, voice | Verified in unit/API tests | 30-MCQ exam, voice, PDF export **not browser-tested** |
| 21 | Company intelligence | Verified for the 5 companies | M2 (wrong company match) still open |
| 22 | SQLite relational store | Verified | No retention or delete (Phase E) |
| 25C–E | Curriculum, quality controller, disclaimer | Verified | Curriculum persistence not browser-tested |
| 26 | LMS (LTI 1.3) | Dropped 2026-12-04 | — |
| 27 | Go + Wails desktop shell | **Not verified** | Go toolchain not run here; token injection via `ExecJS` unverified (KT blocker 6) |
| 28 | Real-time WebRTC audio | Planned | Not started |
| 29 | ATS webhooks (Greenhouse, Lever, Workday) | Planned | Not started |
| 30–32 | Desktop migration, UI theme, alignment | Complete | — |
| 33 | Functional and non-functional test matrix | Complete | — |
| 34 | PDF and DOCX ingestion | Complete | DOCX reading order fixed (O1) |
| 35–36 | Motion system, performance pass | Complete | — |
| **A** | Input trust: parser preview, scan detection, layout checks | **Done this session** | Readability module `9121aab`; preview in UI `f97b18e`. Scan detection is a 50-character heuristic only |
| **B** | Keyword coverage with synonym table | **Done this session** | `39a3a0c`, fix `a7e3275`. Browser-tested once; strict phrase matching |
| **C** | Bullet checks, source-cited rewrites, probes tied to gaps | Not started | — |
| **D** | Labelled evaluation set (20–30 resumes/JDs), metrics, property tests | Not started | Needs user decision on the Hypothesis dev dependency |
| **E** | Retention setting, delete-session action, encryption decision | Not started | Plain-text resumes in SQLite today |
| Backlog | LoRA domain adapters | Unscheduled | — |

---

## 2. What must happen before launch

### 2.1 Blockers (launch cannot proceed without these)

| # | Item | Why | Owner decision? |
|---|---|---|---|
| B1 | Close the unauthenticated sidecar on the double-click path (S1) | Any local process can call every `/api/*` route | No (engineering) |
| B2 | Stop persisting the Gemini API key in `localStorage` (S2), or document and accept it | Contradicts the documented "in memory only" policy | **Yes** — accept, or move to session memory |
| B3 | Fix `requirements.txt` so a clean install runs the sidecar (S7) | `starlette` and `uvicorn` are imported but not listed; `pypdfium2` and `pdfminer.six` are used by the parser fallback but not listed | No |
| B4 | Fix the open high-severity defects still listed in the 2026-12-04 E2E report that remain open (see §3.1) | Wrong or silent results for users | No |
| B5 | Privacy notice and consent for sending resume and JD text to Google's Gemini API | Candidate personal data leaves the machine | **Yes** — wording and where it is shown |
| B6 | Verify the Go and Wails desktop build, including token injection (KT blocker 6) | The desktop build is the documented production shell | No (needs a Go toolchain) |
| B7 | Resolve the frontend ownership decision in the build (the vanilla UI is canonical per the user's decision; the React build still writes to the same `dist` folder) | Running the React build deletes the shipped UI | Decision made: keep vanilla. Code change still pending |
| B8 | Retention and delete for stored resumes (Phase E) | ~1,598 sessions in the local database, some from test runs; no delete action exists | **Yes** — retention period and default |

### 2.2 Should-fix before a wider release

- M1 malformed JSON returns 500 (14 `request.json()` call sites; only 2 appear guarded).
- M3 any file type is accepted by `/api/parse/document` (no allow-list).
- H6 JSON request bodies have no size cap except the parse route (`MAX_REQUEST_BYTES` only covers the parse path in practice).
- M5 mobile layout at 375 px is broken; 19 touch targets are under 44 px.
- Section detection drops all-caps lines (see §3.2, bug N2).
- CI: `.github/workflows/ci.yml` still names `streamlit_app.py` and Streamlit env variables; it compiles stale paths and installs `ffmpeg` needlessly. The Python 3.12 matrix entry has not been run.
- Documentation drift: `PROJECT_STATUS.md` says 151 tests; `GITHUB_DEPLOYMENT_AND_PUSH_STRATEGY.md` describes the retired Streamlit deployment.

### 2.3 Nice to have (can follow launch)

See §5 (automations and features).

---

## 3. Bugs

### 3.1 Open from the 2026-12-04 E2E report (status re-checked where noted)

| ID | Sev. | Defect | Status on 2026-12-06 |
|---|---|---|---|
| H1–H5 | High | Fabricated exam state, scoring off by one, empty question bank, hardcoded figures, fake "Instant Demo" verdict | **Fixed** per the 2026-12-04 fix pass and commit `96b7da7`; not re-run in this session |
| H6 | High | Quadratic regex on long lines (DoS) | **Parser fixed**; JSON body size cap **still open** |
| M1 | Med | Malformed JSON returns 500 | **Open** (only 2 of 14 call sites appear guarded) |
| M2 | Med | Company intel matches the wrong company (GlobalTech → McKinsey) | **Open**, not traced |
| M3 | Med | Any file type accepted | **Open** |
| M4 | Med | Blank or scanned PDF reports success | **Partly addressed**: the readability check reports `no_text_layer` (critical) when text is under 50 characters |
| M5 | Med | Mobile 375 px layout broken, touch targets under 44 px | **Open**, not re-tested |
| L1 | Low | Export with no analysis returns a blank PDF | Open, not re-tested |
| L2 | Low | Curriculum toggle reports success for an unknown task | Open, not re-tested |
| L3 | Low | Wrong HTTP method returns 404, not 405 | Not re-checked on the current code. The stale sidecar returned 405 for an unknown POST path, so this may already be fixed |
| L4 | Low | Benchmark label not synced to the analysed role | Open, not re-tested |
| L5 | Low | Offline readiness uses an invented formula (`40 + 0.45 × match`) | Open. It is labelled as offline, but it is still shown |

### 3.2 New bugs found in this session

| ID | Sev. | Defect | Where | Notes |
|---|---|---|---|---|
| N1 | High (ops) | The sidecar on port 8000 (PID 2364) is stale. It predates the keyword endpoint and returns 405 for the new route. Users who keep it running get no keyword panel, silently | Running process | Restart after deploying. Not a code defect |
| N2 | Med | `split_sections` drops unrecognised all-caps lines entirely. A skill line such as `SQL` alone in the skills section is lost from the section content | `utils/heuristic_extractors.py:143` | The same bug was fixed in the keyword module (`a7e3275`) but not here. Fit and resume extraction may miss skills |
| N3 | Med | On two-column resumes, the keyword panel attributes content to the wrong section. "Docker" is shown as "experience, line 15" although it comes from the sidebar. The panel does not warn when the parse check flagged column order | `utils/keyword_coverage.py`, `frontend/dist/index.html` | Browser-verified |
| N4 | Low | Keyword panel shows "SQL experience" for the JD requirement "3+ years of SQL experience" | `agents/jd_analyzer` / `extract_jd_requirements` | Years prefix stripped before display |
| N5 | Low | Technical Capability card shows "1 / …" truncated at 800 px | Existing card layout | Seen in the browser test; not checked whether it predates this session |
| N6 | Low | The CI compile step names the non-existent `streamlit_app.py` and `app.py` | `.github/workflows/ci.yml` | `compileall` still exits 0, so this hides stale CI |

---

## 4. Security log

Severity uses the same scale as the E2E report. "Verified" means checked by reading code or running it in this session.

| ID | Sev. | Finding | Evidence | Recommendation |
|---|---|---|---|---|
| **S1** | **High** | The double-click launcher starts the sidecar with no `--token`. Auth is skipped when no token is set, so every `/api/*` route is open to any local process on 127.0.0.1:8000 | `launch.bat:31`; `sidecar/server.py` `verify_bearer_auth` returns `None` when `EXPECTED_BEARER_TOKEN` is empty. Verified by reading the code | Generate a per-run token in `launch.bat` (or require the Go supervisor), pass `--token`, and have the UI read it from the served page. The Go path already does this (`internal/sidecar/manager.go`) |
| **S2** | **Med** | The Gemini API key is saved in `localStorage` under `interviewiq_api_key`, so it persists on disk in the browser profile. This contradicts the documented policy ("held in transient memory only") | `frontend/dist/index.html:3096`, `:1439`. Verified | Keep the key in memory only, or document the trade-off and add a clear "remember key" control with a clear-key action |
| **S3** | Med | CORS allows only local origins (good), but the sidecar listens on 127.0.0.1 with no auth in the launcher path. A local web page cannot read responses cross-origin, but a local non-browser process can call the API | `LOCAL_ORIGIN_REGEX` in `sidecar/server.py` | Covered by S1 |
| **S4** | Med | No file-type allow-list. Any extension is parsed as text, including binaries | M3 in the E2E report | Allow-list `.pdf`, `.docx`, `.txt`, `.md`; reject the rest with 415 |
| **S5** | Med | No JSON body size cap on most routes, so one request can make the sidecar read an unbounded body and parse it | `MAX_REQUEST_BYTES` only applies to `/api/parse/document` | Add a body-size middleware for all `/api/*` routes |
| **S6** | Med | 27 `innerHTML` assignments in the shipped UI. A single-line scan found no unescaped interpolation, but multi-line template sinks have not been audited | `frontend/dist/index.html` | Run a full sink audit, or move to `textContent` / a template helper that escapes by default. The R8 regression test covers only part of the file |
| **S7** | Med | `requirements.txt` is unpinned (`>=`), omits `starlette`, `uvicorn`, `pypdfium2`, `pdfminer.six`, and still lists `streamlit`. No vulnerability scan has been run (`pip-audit` is not installed in the venv) | `requirements.txt`; venv check | Pin versions with a lock file, remove `streamlit`, add the missing packages, and run `pip-audit` in CI |
| S8 | Low | Secrets: the repository history was rewritten on 2026-11-22 to remove a leaked key, and later scans found none. No scan has run since the 2026-12-04 changes | `docs/PROJECT_LOG.md` sessions 30 and 33 | Run a secret scanner (for example `gitleaks`) in CI and as a pre-commit hook |
| S9 | Low | Candidate PII at rest: `data/interviewiq.db` holds ~1,598 sessions (some test runs) in plain text. The database is git-ignored | KT section 6 and 12 | Phase E: retention, delete action, and an encryption-at-rest decision |
| S10 | Low | No audit log. Auth failures, deletions and key changes are not logged | `verify_bearer_auth`, no logging call | Add a structured security log: auth failures, key validation, deletes (no secrets, no candidate text) |
| S11 | Low | Third-party data flow: resume and JD text is sent to Google's Gemini API | KT section 4 | Privacy notice and consent (blocker B5); document the retention on Google's side |
| S12 | Info | Parameterised SQL and path-traversal checks pass; CORS and upload size cap pass (E2E report §3) | Re-verified in the 2026-12-04 suite | Keep as regression tests |
| S13 | Info | Dangerous Python APIs (`eval`, `exec`, `pickle`, `shell=True`, `os.system`, `yaml.load`) are not used in the project code | Grep, 2026-12-06 | Add `bandit` to CI to keep it that way |

---

## 5. Missing features and automations

### 5.1 Missing product features
1. **Phase C:** deterministic bullet checks (measurable outcome, action verb), then LLM rewrites that must cite their source bullet.
2. **Phase D:** labelled evaluation set (20–30 anonymised documents), metrics per release, and property tests (needs approval for Hypothesis).
3. **Phase E:** retention setting, delete-session action, and a decision on encryption at rest.
4. **Scanned-PDF OCR:** the `ocr-marker` skill exists; a fallback could turn image-only PDFs into text (M4 currently only warns).
5. **User accounts:** the `users` table exists and is used for candidate records, but there is no login or account flow. Decide whether launch is single-user (desktop) or multi-user (web).
6. **Export controls:** an option to export or share a dossier without candidate contact details.
7. **Mobile UI:** collapsible sidebar and 44 px touch targets (M5).
8. **Report wording:** replace the offline readiness formula (L5) with a clearly labelled estimate, or hide it.

### 5.2 Automations to add
1. **CI hardening:** update `ci.yml` to remove Streamlit references, run `bandit`, `pip-audit`, and a secret scanner; add the Python 3.12 run to the required checks; run the browser smoke test (the one used this session) on a schedule.
2. **Pre-commit hooks:** unit tests on changed modules, secret scan, and the docs regeneration script (`scripts/build_docs_and_docx.py`).
3. **Dependabot or Renovate:** weekly dependency PRs with pinned versions.
4. **Scheduled `pip-audit`** and `npm audit` for the React scaffold.
5. **Docs drift check:** fail CI when the test count in `PROJECT_STATUS.md` differs from the suite (or generate it).
6. **Release pipeline:** Wails build on a Windows runner, signed installer, and a smoke test of the built app.
7. **Observability:** a `/health` detail page for operators (already partly provided by `/api/telemetry`, behind auth), plus structured logs with request IDs.

---

## 6. Improvements (non-blocking)

- **Duplicate logic:** `split_sections` in `utils/heuristic_extractors.py` and `_resume_lines_with_sections` in `utils/keyword_coverage.py` now behave differently for all-caps lines. Merge them after fixing N2.
- **Readability cost:** `parse_document` now parses each PDF twice (once for text, once for the readability check). Measure on a 10 MB PDF and reuse the extraction if it matters.
- **Synonym table:** 17 groups. Extend through the labelled set (Phase D), not by guessing.
- **Keyword matching:** phrase matching is strict about order ("Team management" vs "Managed a team"). Consider a token-set rule with a reviewed threshold, measured in Phase D.
- **Documentation debt:** `PROJECT_LOG.md` has duplicate session numbers (#10, #13, #26, #28); `KT_DOCUMENT.md` section 10 still says 151 tests and cites the old commit; `GITHUB_DEPLOYMENT_AND_PUSH_STRATEGY.md` describes Streamlit Cloud.
- **Dead paths:** the React scaffold (`frontend/src`) has no `node_modules` and no build. Either finish the port or remove it from the release until it is verified.
- **Legacy dependencies:** `streamlit` in `requirements.txt` and `streamlit_app.py` references in CI.

---

## 7. Test coverage snapshot

- 200 automated tests pass (20 files). Suites: functional matrix, non-functional (latency, concurrency, SQL-injection), sidecar API, agents, quota and cache, database, PDF, speech, timer and proctor, quality controller, company intel, UAT regression (R1–R21), desktop stack configuration, parse readability (17), keyword coverage (18).
- **Not covered by automated tests:** browser flows for the 30-MCQ exam, voice simulator, PDF download, curriculum persistence, mobile layout, and the desktop (Go) build.
- **Not run:** live Gemini calls (all runs used the offline failsafe path), k6 load tests, WCAG audit (`@axe-core`), CWV measurement.

---

## 8. Recommended launch sequence

**Stage 0: security and correctness (blockers B1–B4, B7).** Estimated scope: auth on the launcher, key storage decision, requirements file, open high and medium defects.

**Stage 1: privacy and data (B5, B8).** Privacy notice, consent text, retention and delete, and the encryption decision.

**Stage 2: desktop build (B6).** Build and smoke-test the Wails app on Windows, including token injection and the sidecar lifecycle.

**Stage 3: verification.** Re-run the 2026-12-04 E2E checklist on the final build, add browser tests for the exam, voice, PDF and mobile layout, run `bandit`, `pip-audit`, the secret scan, and CWV measurements. Record the output in `docs/`.

**Stage 4: controlled release.** Internal pilot with a few users, monitor the security log (S10), then general launch.

**Exit criteria:** all blockers closed; 0 open high-severity items; the full suite, the browser smoke test, and the security scans pass on the release commit; the privacy notice is approved.

---

## 9. Decisions needed from the user

1. Accept localStorage for the Gemini key, or move it to session memory (S2).
2. Single-user desktop launch, or multi-user web launch (affects §5.1 item 5 and S1).
3. Privacy notice wording and where it appears (B5).
4. Retention period and default for stored resumes and JDs (B8).
5. Whether to add the Hypothesis dev dependency for property tests (Phase D).
6. Whether to remove the React scaffold from the release until it is verified.
