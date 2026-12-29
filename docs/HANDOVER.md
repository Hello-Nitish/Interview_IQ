# InterviewIQ 2.0: handover

## Run it

1. Double-click `build\electron\InterviewIQ-Setup-3.0.0.exe`.
   (SHA-256 of the 3.0.0 installer: `397855BF7505C4EF64F852E9911FD4F93D7D5687FB242256873FD24872AD4A64`.
   Uninstall any 2.x InterviewIQ first; your data stays.)
2. Windows SmartScreen warns because the installer is not signed: choose **More info**, then **Run anyway**.
3. Open **InterviewIQ** from the Start menu.
4. Click **Instant Demo** to see the whole flow, or upload a resume and a job description and run the pipeline.

Needs Windows 10 or 11 with the WebView2 runtime. No Python or other setup.

## What you get

- Reads PDF (including scans), DOCX, ODT, RTF, HTML, TXT and MD.
- "What we read": name, jobs, years and skills, so you can spot a misreading.
- One verdict per requirement (Met, Partly, Not shown, Check by hand) with the resume line behind it.
- Readability report, content score, bullet review, keyword coverage.
- Edit requirements and override verdicts, compare saved candidates, download a Word resume.
- Question bank, 30-question exam, voice practice, feedback, 7-day plan.
- PDF and data exports; retention and delete-all controls.

## Gemini key (optional)

Without a key everything runs on this computer. With a key (app settings, after accepting the privacy notice)
resume and job text go to Google. Name, email, phone and links are removed first; a postal address is not.
The live Gemini path has **not** been tested with a real key.

## Meaning match (optional, developer setup)

"Check by hand" suggestions need model files in `%LOCALAPPDATA%\InterviewIQ\models\qwen3-embedding` and
`...\qwen3-reranker` (`model.onnx`, `tokenizer.json`; copies are in `build\models` on the build machine,
about 1.6 GB together). The app works without them.

## Your data

`%LOCALAPPDATA%\InterviewIQ` holds the database, saved sessions and `sidecar.log`. Uninstall keeps it.

## Build it again

```powershell
.venv\Scripts\python.exe scripts\build_sidecar.py --with-ocria
cd electron; npm ci; npm run dist
```

Tests: `python -m unittest discover -s tests -p "test_*.py"`, `cd electron; npm test`,
`python scripts/benchmark.py`, `python scripts/eval_match.py`, `python scripts/eval_parser.py`.

## To do when a fix appears

- The security scan in `.github/workflows/ci.yml` ignores Pillow advisory GHSA-rr9w-vmjp-9cg9 (`ImageMath`, no
  fixed release at the time of writing). Nothing here calls `ImageMath`. When Pillow publishes a fix, update
  `requirements.lock` and delete the `--ignore-vuln` flag.

## Known limits

- Accuracy is measured only on generated resumes. Check verdicts before relying on them.
- Skill finding is weak for fields outside the built-in lists unless the job asks in words the resume uses.
- Without a Gemini key, exam questions test general judgement, not the subject, and are labelled so.
- The installer is unsigned. It has been tested on one computer.
- Not built: a React interface (the shipped interface is still the Tailwind page; `frontend/src` is an unfinished port),
  a typed API (FastAPI), and the local text model.
- Licences: the OCR model is for research and education use; see `THIRD_PARTY_NOTICES.txt`.
