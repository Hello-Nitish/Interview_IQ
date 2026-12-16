# 2.0 progress (branch release/2.0, local only)

| Phase | State |
|---|---|
| 0 consolidate | done |
| 1 benchmark, known defects | done (84 open + 36 sealed generated cases, not 120 rendered files; no scans yet) |
| 2 extraction | partly: years and prose fixes; no new domain dictionaries or typed records |
| 3 typed API | not started |
| 4 meaning match | embedding done as "Check by hand" suggestion (report half 75% right, 50% false accept); no reranker, no in-app downloader |
| 5 model extraction | Gemini guards done earlier; no google-genai migration, no local model |
| 6 verdicts | evidence quotes, Partly, Check by hand; no override or editable weights |
| 7 documents | HTML, RTF, ODT done; no photo cleanup or hidden-text flag |
| 8-11 React UI, features, security pass, Electron | not started |
| 12-13 test campaign, release | not started |

Next: Phase 3, then 8 and 9 (user-visible), then 10, 11, 12, 13. The reranker (Phase 4) is the way to make
meaning matches trustworthy enough to count. Model files live in build/models (gitignored).
