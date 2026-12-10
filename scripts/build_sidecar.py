"""
scripts/build_sidecar.py
Builds the packaged sidecar (a PyInstaller one-folder app) and puts it beside the desktop app, where
the Go shell looks for it: build/bin/sidecar/sidecar.exe.

    pip install pyinstaller          (dev tool only; not in requirements.txt)
    python scripts/build_sidecar.py
    wails build                      (the shell finds build/bin/sidecar/ next to InterviewIQ.exe)

Read-only resources are bundled at the same relative paths the code already uses (frontend/dist,
data/keyword_synonyms.json, data/rubrics). The database, saved sessions and audit log are not
bundled: the shell points them at %LOCALAPPDATA%\\InterviewIQ.

The optional OCR extra (RapidOCR, about 205 MB) is left out of the bundle on purpose; scans then
get the clear "this is a scan" message. Pass --with-ocr to include it.
"""

import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEP = ";" if os.name == "nt" else ":"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-ocr", action="store_true", help="include RapidOCR (adds about 205 MB)")
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "bin", "sidecar"))
    args = ap.parse_args()

    work = os.path.join(ROOT, "build", "pyinstaller")
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--console",
        "--name", "sidecar", "--distpath", os.path.join(work, "dist"), "--workpath", os.path.join(work, "work"),
        "--specpath", work,
        "--paths", ROOT,
        "--add-data", f"{os.path.join(ROOT, 'frontend', 'dist')}{SEP}frontend/dist",
        "--add-data", f"{os.path.join(ROOT, 'data', 'keyword_synonyms.json')}{SEP}data",
        "--add-data", f"{os.path.join(ROOT, 'data', 'rubrics')}{SEP}data/rubrics",
        "--collect-data", "pdfminer", "--collect-all", "pypdfium2", "--collect-data", "reportlab",
        "--collect-data", "docx", "--collect-data", "pdfplumber",
        # speech_recognition ships its FLAC encoder as a data file; transcription fails without it.
        "--collect-data", "speech_recognition",
        "--hidden-import", "uvicorn.logging", "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto", "--hidden-import", "uvicorn.lifespan.on",
        "--exclude-module", "streamlit", "--exclude-module", "tkinter", "--exclude-module", "matplotlib",
        "--exclude-module", "pytest", "--exclude-module", "hypothesis",
        # Only present in a dirty environment (leftover streamlit); the app never imports them.
        "--exclude-module", "pandas", "--exclude-module", "pyarrow", "--exclude-module", "streamlit",
    ]
    if not args.with_ocr:
        cmd += ["--exclude-module", "rapidocr_onnxruntime", "--exclude-module", "cv2"]
    cmd.append(os.path.join(ROOT, "scripts", "sidecar_entry.py"))

    print("Running:", " ".join(cmd[:6]), "...")
    subprocess.run(cmd, check=True, cwd=ROOT)

    built = os.path.join(work, "dist", "sidecar")
    if os.path.isdir(args.out):
        shutil.rmtree(args.out)
    shutil.copytree(built, args.out)
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(args.out) for f in fs)
    print(f"Sidecar written to {args.out} ({size / 1024 / 1024:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
