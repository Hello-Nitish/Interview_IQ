# ATS Research, Project Gap Analysis and Next-Phase Plan

**Date:** 2026-12-04
**Scope:** How applicant tracking systems (ATS) and online resume analyzers parse and score resumes, what that means for InterviewIQ, what the 2026-12-04 UAT found, and what to build next.
**Status:** Research note. No code changed for ATS compatibility in this document. Items marked *Verified in code* were checked against the repository; items marked *Source claim* come from web sources and are not independently verified.

---

## 1. Executive summary

- ATS products are mostly **parsers first, filters second**. A resume is converted to structured fields (name, contact, title, employer, dates, skills, education) and then matched to a requisition. Layout failures at the parse step are the most common cause of "invisible" resumes.
- Most online "ATS score" tools are **keyword-coverage scores against one job description**. The best-known tool (Jobscan) does not publish its formula; its own pages describe a 0–100% match built from hard skills, education, job title, soft skills and keywords, with variant matching added in October 2023 (see §2.3).
- Vendors disagree on the importance of layout (multi-column, tables, graphics). The safe consensus is: single column, standard headings, plain text, no content in headers, footers, text boxes or images.
- InterviewIQ already does the **semantic/qualitative** part well (Gemini multi-agent review, interview probes, question bank). Its weakest area is the **document-to-text step**, which decides everything downstream. That step has a confirmed reading-order defect for DOCX and no layout or scan-quality feedback for the user.
- Our offline failsafe was dishonest in several places (invented requirements, invented candidate details, substring matches that matched a single letter). UAT fixed most of this; the JD requirements baseline and the fit scoring are now evidence-only (§4).

---

## 2. What the research says

### 2.1 How a resume is processed by an ATS

Shared pipeline described by the sources:

1. **Ingest** the uploaded file (PDF, DOCX, sometimes image, sometimes plain text).
2. **Extract text** in reading order. Columns, tables and text boxes are where extraction usually breaks.
3. **Segment sections** using known labels ("Work Experience", "Education", "Skills") via rules or a trained classifier. Non-standard headings such as "Career Journey" or "My Story" are often misclassified.
4. **Parse entities**: contact details, employers, job titles, dates, degrees, skills. Newer parsers are statistical or neural; older ones use rules and gazetteers.
5. **Match** to the requisition: keyword or Boolean match (Taleo-style), semantic match, or a ranked score ("Req Rank" in Taleo).
6. **Route** to a recruiter. Some systems apply knockout questions (for example, right to work) that can disposition a candidate automatically.

Sources: [How ATS Systems Actually Work](https://blakecrosley.com/work/ats-insider), [How resume parsers actually work](https://resumeoptimizerpro.com/blog/how-resume-parsers-actually-work), [Workable: how an ATS reads resumes](https://resources.workable.com/blog/how-ATS-reads-resumes/).

Vendor-specific behaviour reported by the sources (treat as indicative):

| System | Reported behaviour | Confidence |
|---|---|---|
| Workday | Handles standard formats; struggles with non-standard headings, multi-column layouts and content inside tables. Autofill from upload often wrong. | Blog sources, not vendor docs |
| Taleo (Oracle Recruiting) | Described as the strictest parser by one tester; literal keyword and Boolean matching; "Req Rank" ranks applicants against the JD. | Blog sources |
| Greenhouse | Reported not to auto-reject; oversized files or anonymised data can cause a parse to fail. | Blog sources |

Sources: [Workday, Taleo and Greenhouse, how they read your resume](https://apply-mate.com/blog/workday-taleo-greenhouse-ats), [ATS Basics](https://atsverification.com/blog/what-is-an-ats-how-it-reads-your-resume/).

### 2.2 Layout and parsing failures

- **Multi-column and tables:** the majority view is that they scramble parsing. Jobscan recommends single column for anything an ATS must read ([Jobscan: tables and columns](https://www.jobscan.co/blog/resume-tables-columns-ats/)).
- **Headers and footers:** commonly skipped, so contact details placed there can disappear ([Jobscan](https://www.jobscan.co/blog/resume-tables-columns-ats/)).
- **Graphics:** skill bars and icons are images. Source claim: many ATS do not run OCR, so their content is lost ([Jobscan](https://www.jobscan.co/blog/resume-tables-columns-ats/)).
- **Counterpoint:** Enhancv argues the two-column warning is outdated and cites a 2023 Textkernel explanation of multi-column handling. Enhancv sells two-column templates, so the claim has a commercial interest. Its own test found skills sections parsed at 65% for single-column versus 46% for double-column resumes ([Enhancv two-column test](https://enhancv.com/blog/two-column-resume-ats-test/)).
- **Numbers:** a scale.jobs claim of 93% vs 86% parse accuracy (single vs multi-column) has no cited study. **Unverified.**
- **Scanned PDFs:** text-free image PDFs are the failure most likely to hide content regardless of layout ([ATS parsing failures](https://atsverification.com/blog/10-most-common-ats-parsing-failures/)).

Consensus advice that the sources mostly share: single column, standard headings ("Experience", "Education", "Skills"), no tables or text boxes for core content, contact details in the body, selectable text (not images), a standard file type.

### 2.3 How the online analyzers score

**Jobscan** ([checker](https://www.jobscan.co/resume-checker), [October 2023 update](https://www.jobscan.co/blog/product-update-october-2023)):
- Score is a 0–100% match between one resume and one selected JD. Formula not published.
- Inputs listed: hard skills, education (when the JD names an advanced degree), job title, soft skills, other keywords.
- Since October 2023, related variants count (for example "management" matches "manage"), so exact word matching is no longer required.
- Resume length and measurable results are excluded from the match rate but still produce tips.
- Recommended target: at least 75%; the vendor says 65% can still work.
- Third-party weightings (keywords 30–40%, formatting 25–35%) are from scale.jobs and **could not be verified**.

**Resume Worded** ([score guide](https://resumeworded.com/score-guide.php)):
- 0–100 score built from weighted checks, not a simple average. Vendor says 85+ is good.
- Shows a *parse view*: the text an ATS would extract. This is the feature most relevant to us (§5, item 2).
- A separate relevancy score measures JD fit; above 80 is described as well matched.

**Rezi, Teal:** the search returned little that is specific. Rezi's guide says real ATS do not usually "score" candidates. We found no usable detail on Teal's analyzer. Treat both as **not researched in depth**.

**Caveat across all of them:** there is no universal ATS score. Each tool's number is its own construct.

---

## 3. What InterviewIQ does today (verified in code)

| Area | Current behaviour | File |
|---|---|---|
| PDF text | `pdfplumber` `extract_text()` in reading order; falls back to pypdfium2, then pdfminer. No column detection, no OCR. | `utils/document_parser.py` (`_extract_pdf`) |
| DOCX text | Walks the body in document order, so tables sit where they are in the file (fixed 2026-12-04). Merged cells are emitted once. Headers, footers and text boxes are not read. | `utils/document_parser.py` (`_extract_docx`) |
| Scanned PDF | No selectable text yields empty text, reported as a generic extraction failure. No "this looks like a scan" message. | `utils/document_parser.py` |
| Section split | Heading aliases with whole-line matching; unknown ALL-CAPS heading closes a section. | `utils/heuristic_extractors.py` |
| Skill matching | Whole-token phrase match; single-letter skills match only an exact token. No synonym or variant table. | `utils/heuristic_extractors.py` (`requirement_matches`) |
| Fit scoring (LLM path) | Gemini agent review. Composite = 0.45 × Fit + 0.55 × Test. Technical match = matched mandatory ÷ total mandatory × 100. | `agents/fit_analyzer.py`, `agents/feedback_agent.py` |
| Fit scoring (offline) | Evidence-only: requirement is "Matched" only when a resume skill, project tool or education degree matches. Experience points from stated years. | `agents/fit_analyzer.py` (`_generate_failsafe_fit`) |
| JD requirements (offline) | Read from the JD's own Mandatory / Preferred labels and the lines beneath them. Empty when the JD has no such section. | `agents/jd_analyzer.py`, `utils/heuristic_extractors.py` |
| Resume skills (offline) | Catalog matches plus skills the candidate literally lists (inline "Skills:" lines and the Skills section). | `agents/resume_reviewer.py` |

---

## 4. UAT findings (2026-12-04)

### 4.1 Fixed and verified

| # | Defect | Fix | Verification |
|---|---|---|---|
| R1 | Tests wrote into the real user database | Test isolation via `INTERVIEWIQ_DB_PATH` / `INTERVIEWIQ_SESSIONS_DIR` (`tests/_isolation.py`) | `TestR1TestIsolation` |
| R2 | CORS allowed any origin | Local origins only (`LOCAL_ORIGIN_REGEX`) | `TestR2CorsPolicy` |
| R3 | No upload size cap (25 MB accepted) | 10 MB decoded cap, 413 response | `TestR3UploadCap` |
| R4 | `/api/sessions` returned every row (480 KB) | `limit` / `offset` pagination, default 50 | `TestR4SessionsPagination` |
| R5 | JD role taken from a skills line | Label-first role extraction | `TestR5JdRoleHeuristic` |
| R6 | Resume name returned "Candidate" for typical resumes | Name heuristic from header lines | `TestR6ResumeNameHeuristic` |
| R7 | Launcher killed any process on port 8000 | `scripts/free_port.ps1` stops only `sidecar.server` processes | `TestR7LauncherSafety` (verified against an unrelated process on another port) |
| R8 | Stored XSS through candidate name / role in the UI | `escapeHtml` and `safeUrl` at every innerHTML / href sink | `TestR8UiEscapesStoredData`; payload verified as text in the browser |
| R9 | UI never sent the bearer token in token mode | Sidecar injects `window.IQ_API_TOKEN`; UI sends `Authorization` | `TestR9*` |
| R10 | Step 1 closed early by a stray `</div>`; main column blank | Removed stray tag; strict tag-balance check | `TestR10MarkupStructure` |
| R11 | Offline fit fabricated a baseline, "CAND-INT-101", partial matches; substring rule matched one-letter skills | Evidence-only fit failsafe | `TestR11FitFailsafeEvidence` |
| R12 | Fit panel read fields the API never returned ("0 / 0 Skills", "No direct matches yet") and fell back to "Aarav Sharma" / 85% | Fit panel derives values from `requirements_matrix`; no fabricated fallbacks in the fit views | `TestR12UiFitMapping`; rendered in the browser (4 / 5 mandatory, 80%) |
| R13 | Offline JD parser returned a fixed list of requirements that was not in the JD | Requirements read from the JD text only | `test_jd_requirements_come_only_from_the_jd_text` |
| R14 | Offline resume parser dropped skills the candidate listed (PostgreSQL, FastAPI) | Inline and section skill lists read as evidence | `test_pdf_style_inputs_score_from_listed_skills` |
| R15 | DOCX tables appended after all paragraphs, so table-based resumes read out of order (`Experience` before its rows) | `_extract_docx` walks the body XML in document order; merged cells emitted once | `TestR15DocxReadingOrder` (3 tests; the old ordering is confirmed to fail) |

Current status: **151 / 151 unit tests pass** (`python -m unittest discover -s tests -p "test_*.py"`).

### 4.2 Open defects

| # | Severity | Defect | Evidence | Proposed fix |
|---|---|---|---|---|
| O1 | Fixed 2026-12-04 (was High) | DOCX reading order: table content was appended after all paragraphs | Code read, then confirmed by building a DOCX and checking the old output order | Fixed: body walked in document order (see R15) |
| O2 | High | Two frontends collide on `frontend/dist` (`vite.config.ts` `emptyOutDir: true` would erase the shipped UI) | Config and file listing | **Needs a decision from the user** (keep vanilla UI, or migrate React) |
| O3 | Medium | Demo fallback objects still hold a fixed candidate ("Aarav Sharma", 88%) that appears when the sidecar is unreachable | `frontend/dist/index.html` near the `fitRes` / `onboardRes` fallbacks | Show an error state instead of demo data, or label demo data visibly |
| O4 | Medium | Scanned PDF gives a generic failure | `_extract_pdf` returns empty | Detect "no text layer" and tell the user to export a text PDF |
| O5 | Medium | JD company and role on a single title line ("FinTech Global - Senior Python Infrastructure Engineer") take the whole line as the role | Browser check | Split on " - " / " at " with a title-word test |
| O6 | Low | Tailwind Play CDN and Google Fonts are render-blocking; first paint about 652 ms in the baseline measurement | Baseline measurement (not re-measured this pass) | Compile Tailwind; self-host fonts (needs npm access) |
| O7 | Low | POST-only routes return 404 for the wrong method (static mount catches them) | UAT | Explicit 405 handling |
| O8 | Low | Header telemetry chip shows a long device string in its tooltip | Browser | Trim the string |
| O9 | Open | Old database holds 1,598 sessions, some from earlier test runs | `data/interviewiq.db` | Purge only with the user's explicit approval |

**Not yet UAT-tested in a browser this pass:** 30-MCQ exam (select, flag, submit), 7-day curriculum checkboxes persisting across reload, PDF export, sidebar session load, command palette (Ctrl+K), sidebar toggle (Ctrl+B), 390 px mobile layout, document upload dropzone. These remain on the list.

---

## 5. Recommended next phase

Ordered by value to the candidate and by how much they depend on the document-to-text step.

### Phase A: make the input trustworthy (small, high value)

1. **DOCX reading order (O1): done 2026-12-04.** The document body is walked in order so tables and paragraphs interleave correctly. Tests build a table-based DOCX and check that `Experience` comes before its rows (`TestR15DocxReadingOrder`).
2. **Show "what the parser sees" after upload.** Display the extracted text, detected sections, and a warning list (multi-column suspected, table content, no text layer, no contact line). This mirrors the parse view that Resume Worded uses and is the most practical improvement for candidates.
3. **Scan detection** (O4): if a PDF has pages but no text layer, say so and suggest exporting a text PDF.
4. **Layout risk checks** that do not need an LLM: detect multi-column text from word x-positions in pdfplumber, detect tables and text boxes in DOCX, and flag content that is only in headers or footers.

### Phase B: deterministic, explainable keyword analysis

5. **Synonym and variant table** for skills and degrees (for example "Power BI" / "PowerBI", "SQL" / "Structured Query Language", "MBA" / "Master of Business Administration") plus light stemming ("manage" / "management"). Keep it a curated, reviewable JSON file, not a learned model.
6. **Keyword coverage report** shown next to the LLM fit: which JD keywords are present, which are missing, and where each was found (section and line). This makes the score auditable, which vendors do not offer.
7. **Invariants stay as they are**: composite = 0.45 × Fit + 0.55 × Test, technical match = matched mandatory ÷ total mandatory × 100. Any new keyword score is shown separately and never blended into these without a decision.

### Phase C: qualitative processing (the LLM's proper job)

8. **Bullet-level review:** for each experience bullet, flag missing measurable outcome, weak action verb, or unclear scope. These checks are deterministic first (a number or % present; a verb list), then the LLM writes the suggestion.
9. **Evidence guardrail on rewrites:** every suggested rewrite must cite the source bullet it came from; any claim not in the source is rejected. This extends the failsafe honesty rule to the LLM output.
10. **Role-specific interview probes** tied to the exact gaps in the keyword coverage report, not generic prompts.

### Phase D: measure before claiming

11. **Labelled evaluation set:** 20–30 anonymised resumes and JDs with hand-labelled sections, skills, degrees and years. Report section-detection accuracy, skill recall and name / education accuracy per release. Without this, parser changes cannot be shown to help.
12. **Property tests** for the parsers (Hypothesis is not in the venv; adding it is a dev-tooling decision for the user).

### Phase E: data handling

13. **Resume data retention:** resumes and JDs are stored in SQLite in plain text. Add a retention setting and a delete-session action. Encryption at rest is a separate decision.

### Explicitly not recommended now

- Copying vendor scoring formulas. None are published, and the cited weights are unverified.
- Promising an "ATS pass rate". No source gives a reliable number, and the offline and LLM paths would disagree.
- Adding a second frontend before the `frontend/dist` decision (O2) is made.

---

## 6. Decisions needed from the user

1. **Frontend ownership (O2):** keep the vanilla `frontend/dist` UI as the shipped app and move the React scaffold to its own folder, or migrate to React? The Vite config must not empty the shipped UI until this is decided.
2. **Demo data (O3):** remove the fixed demo candidate from the fallback path, or keep it as a clearly labelled demo?
3. **Old sessions (O9):** purge the test-era sessions in `data/interviewiq.db`? Not done without approval.
4. **Commit:** nothing from this pass has been committed.

---

## 7. Limits of this research

- Searches returned mostly vendor blogs and product pages. No independent, peer-reviewed study of ATS parsing was found.
- Rezi and Teal were not researched in depth.
- Percentages and weights from third-party sites were not verified and are not used for any decision here.
- The offline fit path is a heuristic. It matches skills and degrees by name only; prose-only evidence in experience bullets is not searched. A "Missing" status means "no matching skill, tool, project or degree was found", not "the candidate lacks the skill".

---

## Sources

- [How ATS Systems Actually Work](https://blakecrosley.com/work/ats-insider)
- [How resume parsers actually work](https://resumeoptimizerpro.com/blog/how-resume-parsers-actually-work)
- [Workable: how an ATS reads resumes](https://resources.workable.com/blog/how-ATS-reads-resumes/)
- [Workday, Taleo and Greenhouse, how they read your resume](https://apply-mate.com/blog/workday-taleo-greenhouse-ats)
- [ATS Basics (ATS Verification)](https://atsverification.com/blog/what-is-an-ats-how-it-reads-your-resume/)
- [ATS parsing failures (ATS Verification)](https://atsverification.com/blog/10-most-common-ats-parsing-failures/)
- [Jobscan: tables and columns](https://www.jobscan.co/blog/resume-tables-columns-ats/)
- [Jobscan resume checker](https://www.jobscan.co/resume-checker)
- [Jobscan product update, October 2023](https://www.jobscan.co/blog/product-update-october-2023)
- [Resume Worded score guide](https://resumeworded.com/score-guide.php)
- [Enhancv: two-column resume ATS test](https://enhancv.com/blog/two-column-resume-ats-test/)
- [scale.jobs: ATS resume scanner score meaning](https://blog.scale.jobs/ats-resume-scanner-score-meaning/)

---

## 8. Correction and what was adopted (2026-12-10)

**Correction to sections 1, 2.3 and 5.** A later study (`ATS_REVERSE_ENGINEERING_REPORT.md`, 2026-12-05) found two exceptions to "no vendor publishes a formula". ATS Verification publishes its parse formula, `100 - 15 x critical - 5 x warning - 1 x info`, and Hirenix ships its eight category weights to the browser; a real scan matched both. They are each one vendor's convention. Neither is "the ATS score".

| Finding in the study | In InterviewIQ | Where |
|---|---|---|
| Parse checks with severity and the published penalties | All 11, plus DOCX layout checks | `utils/parse_readability.py` |
| Extracted-text view | "What the parser sees" | `frontend/dist/index.html` |
| Recruiter red-flag checks, not scored | All 9 | `utils/recruiter_checks.py` |
| Eight weighted content categories | Same weights; the checks and thresholds are InterviewIQ's own | `utils/content_score.py` |
| Rule findings first, model writes the advice only | Optional Gemini advice with a guard; untested against the live service | `agents/content_coach.py` |
| Top three improvements | Yes | `utils/content_score.py` |
| Keyword coverage with synonyms, found and missing | Yes | `utils/keyword_coverage.py` |
| File-specific suggestions, rewrites tied to the source bullet | Yes | `utils/bullet_review.py` |
| Show parse and content scores separately | Yes; neither enters the composite | UI |
| Delete and retention for stored resumes | Yes | `utils/data_retention.py` |
| Name check that survives sidebar layouts; "Profile" as a summary heading; threshold boundaries tested | Yes | `tests/test_content_score.py` |

**Not adopted:** the per-field "recruiter search test" (a fixed keyword list per job family; the job description's own requirements are used instead), vendor paywalls and upsells, and any "ATS pass rate".

