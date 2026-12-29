# Changelog

## 3.0.0 (2026-12-29)

- Desktop shell rewritten in TypeScript (Electron). The Go and Wails shell is removed (tag `wails-final`).
  The engine now ends by itself if the app is killed; the window blocks outside navigation and only the
  app's own page may use the microphone.
- Requirement weights (1 to 5) in the review screen.
- A second local model (reranker) confirms "Check by hand" suggestions.
- Installer: `InterviewIQ-Setup-3.0.0.exe`. Uninstall any 2.x install first; data is kept.

## 2.1.0 (2026-12-16)

- Editable requirements, verdict overrides and rescoring on the fit report.
- Compare 2 to 6 saved candidates side by side.
- Download the read resume as a single-column Word file.

## 2.0.0 (2026-12-16)

- Matching: work history with dates, years from dated jobs, skill aliases, prose job descriptions,
  years and degree requirements; readiness floor and cap removed.
- Verdicts per requirement with the quoted resume line; "Partly" and "Check by hand".
- New "What we read" and "Requirement by requirement" panels.
- HTML, RTF and ODT input.
- Identity removed before cloud calls; model-read skills must appear in the resume.
- Exports without source text no longer carry resume lines.
- Audit fixes to sessions, API validation, PDF export, delete-all, desktop shell and exam.
- Installer: Wails 2.17.2, no licence page, OCR engine bundled.
