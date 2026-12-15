# 🎯 InterviewIQ — AI Placement & Interview Preparation Platform

> *Don't Practice Questions. Experience the Interview.*

[![Desktop](https://img.shields.io/badge/Desktop-Go%20%2B%20Wails%20v2-00ADD8.svg)](https://wails.io)
[![Frontend](https://img.shields.io/badge/Frontend-React%2018%20%7C%20TypeScript%20%7C%20Tailwind-38B2AC.svg)](https://react.dev)
[![Sidecar](https://img.shields.io/badge/Sidecar-Python%20DirectML-FFD43B.svg)](https://github.com/microsoft/DirectML)
[![Hardware](https://img.shields.io/badge/Acceleration-DirectX%2012%20DirectML-76B900.svg)](#)
[![AI-Model](https://img.shields.io/badge/LLM-Gemini%20Cascade%20(2.5%20Flash)-4285F4.svg)](https://aistudio.google.com/)
[![Tests](https://img.shields.io/badge/Tests-87%2F87%20Passing%20(100%25)-success.svg)](#)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## 📖 Executive Summary
**InterviewIQ** is an enterprise-grade, multi-agent AI placement coach engineered for candidates preparing for competitive campus and lateral hiring drives. Developed as a capstone project for the **MBA Digital Transformation (DT)** curriculum by **Nitish & Jeevana**, InterviewIQ addresses the fundamental flaws of static question banks and blind ATS scanners by synthesizing dynamic, multi-dimensional candidate evaluation, simulated device layouts, and closed-loop diagnostic retraining.

The platform is built on a high-performance **Go + Wails v2 + React 18 + TypeScript + Tailwind CSS** desktop architecture backed by a local **Python DirectML Sidecar** microservice for on-device hardware-accelerated speech transcription, semantic embeddings, and agent orchestration.

---

## 🔄 The 6-Step Preparation Pipeline

1. **Step 1: Resume & Job Description Onboarding with Multi-Agent Semantic Synthesis**
   - Ingests candidate resumes and job descriptions with automated validation and heuristic fallbacks.
   - Real-time pipeline tracker providing deep transparency across profile ingestion, JD extraction, company intelligence retrieval, fit calculation, question formulation, and 30-MCQ test synthesis.
   - Dynamic Gemini model discovery with Tier 1/2/3 cascade (`gemini-2.5-flash` → `gemini-2.0-flash` → `gemini-1.5-flash` → `gemini-1.5-pro`) and proactive token-bucket rate limiter (<=12 RPM cooldown).

2. **Step 2: Strategic Fit Analysis & Formal Recommendation Engine**
   - 4-column requirements matrix mapping candidate skills to role benchmarks (Direct Match, Adjacent Skills, Critical Gaps, Foundational).
   - Strict technical capability matching formula: $\text{Match \%} = \frac{\text{Matched Skills}}{\text{Total Skills}} \times 100$.
   - Target company leadership DNA cards (Amazon, Google, McKinsey, Goldman Sachs, Microsoft).
   - Instant 1-click **Strategic Fit Report PDF** export via ReportLab vector graphics.

3. **Step 3: Targeted Question Bank with 100% Coverage Checklist**
   - Tailored questions across 5 dimensions: Resume Challenges, Technical Deep-Dives, Scenario Problem Solving, Behavioral STAR Probes, and Gap Defenses.
   - Filterable categories: Core Technical, Behavioral (STAR), System Design, and Live Coding.

4. **Step 4: Timed 30-MCQ Online Test & DirectML Voice Interview Simulator**
   - 30-minute timed exam with 30 scenario-based MCQs mapped to role capabilities.
   - Anti-cheating proctoring safeguards: Window focus/blur change detection, live alert HUD, and option shuffle invariance.
   - DirectML Whisper speech analytics simulator with live HTML5 Canvas audio waveform visualizer.
   - Real-time speech analytics: WPM pacing, filler word detection (*um, like, actually, basically*), and STAR framework compliance scoring.

5. **Step 5: Longitudinal Diagnostic Matrix & Composite Readiness Scoring**
   - Calibrated composite readiness formula: $\text{Readiness} = 0.45 \times \text{FitScore} + 0.55 \times \text{TestScore}$.
   - Priority remediation callouts targeting verified candidate deficit areas.
   - 1-click generation of multi-page publication-quality vector **Candidate Placement Dossier PDF**.

6. **Step 6: Dynamic 7-Day Personalized Micro-Curriculum & Curated Resource Library**
   - Automated 7-day daily study schedule allocating high-priority gaps to Days 1–3, medium gaps to Days 4–5, targeted question drills to Day 6, and mock exam dress rehearsal to Day 7.
   - Curated resource library of free learning materials with interactive checklist persistence directly synchronized to SQLite.

---

## 🏛️ Modern Architecture Overview

```mermaid
flowchart TD
    subgraph UI ["Desktop Shell (Edge App Mode / Wails Webview)"]
        ReactApp["React 18 + TS + Tailwind Single-Page UI"]
        AudioSim["Web Audio API Mic Recorder & Waveform Canvas"]
        Proctor["30-Min Exam Timer & Focus Blur Proctor"]
    end

    subgraph DesktopRuntime ["Native Host Runtime"]
        Launch["launch.bat (Direct-Click Launcher)"]
        Wails["Go Desktop Supervisor (main.go / app.go)"]
    end

    subgraph Sidecar ["Python DirectML Sidecar (Port 8000)"]
        StarletteAPI["Starlette ASGI API Microservice"]
        DirectMLEngine["DirectX 12 DirectML Hardware Accelerator"]
        Embeddings["Semantic Embeddings & Cosine Ranking"]
        WhisperSTT["Whisper Speech Analytics (WPM + STAR)"]
        Orchestrator["Master Multi-Agent Orchestrator"]
    end

    subgraph Persistence ["Persistence & Remote LLM"]
        SQLite[(data/interviewiq.db)]
        GeminiAPI["Google Gemini LLM Cascade (2.5 Flash)"]
    end

    Launch --> StarletteAPI
    Launch --> ReactApp
    ReactApp <-->|HTTP / Bearer Token| StarletteAPI
    StarletteAPI --> DirectMLEngine
    StarletteAPI --> Embeddings
    StarletteAPI --> WhisperSTT
    StarletteAPI --> Orchestrator
    Orchestrator --> GeminiAPI
    Orchestrator --> SQLite
```

---

## 🚀 Quick Start Guide

### Direct-Click Launcher (Windows)
Double-click `launch.bat` in the project root:
```cmd
launch.bat
```
`launch.bat` automatically:
1. Detects Python in `.venv` or system PATH.
2. Starts the Python DirectML Sidecar microservice in the background on port 8000.
3. Verifies readiness via `/health`.
4. Opens the desktop application directly in standalone windowed app mode via Microsoft Edge (`--app=http://127.0.0.1:8000`) or Chrome.

### Desktop app (Windows)
Build it from the project folder (needs Go, the Wails CLI, Node.js and `pip install pyinstaller`):
```powershell
python scripts/build_sidecar.py
```
```powershell
wails build
```
The result is `build/bin/InterviewIQ.exe` with its `sidecar/` folder. Keep the two together: copying
or zipping that pair gives a portable app that needs no Python on the target machine (Windows 10 or 11
with the WebView2 runtime). The build is not code-signed, so Windows SmartScreen warns on first run.
On the first run, choose "More info", then "Run anyway". Check the installer before running it, using
`Get-FileHash build\bin\InterviewIQ-amd64-installer.exe -Algorithm SHA256`; the SHA-256 of the current build is
`473c02883696603780a31d62a43ac8a795a4b004c70cc62a07f6925f78f07e5c`.
A packaged app keeps its data in `%LOCALAPPDATA%\InterviewIQ`. Scanned-PDF OCR is left out unless you
build with `--with-ocr`. A better engine, OCRia-nano, is used first when installed: `pip install liteparse`, then
`lit models pull ocria-nano`. For a release build that reads scans, run `python scripts/build_sidecar.py --with-ocria`
(adds about 100 MB). The OCRia-nano model is licensed for research and education use; this project is for student
research and not commercial. Its licence and `THIRD_PARTY_NOTICES.txt` are installed in the app folder.

For a Windows installer, also install [NSIS](https://nsis.sourceforge.io/) and put `makensis` on PATH:
```powershell
wails build -nsis
```
`build/bin/InterviewIQ-amd64-installer.exe` installs for the current user, without administrator rights,
into `%LOCALAPPDATA%\Programs\InterviewIQ`. Uninstalling keeps your data in
`%LOCALAPPDATA%\InterviewIQ` and clears the app's window profile, including a remembered API key.

---

## 🧪 Automated Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```
```powershell
go test ./...
```
Tests use throwaway databases and run without a Gemini key. CI (`.github/workflows/ci.yml`) also
rebuilds the stylesheet, audits the HTML sinks and runs security scans.

---

## 📁 Repository Structure
```text
├── app.go                     # Wails Go application lifecycle & sidecar bindings
├── go.mod                     # Go module definitions
├── launch.bat                 # One-click Windows desktop launcher
├── main.go                    # Go desktop window initialization & asset embed
├── wails.json                 # Wails v2 desktop configuration
├── internal/
│   └── sidecar/               # Go sidecar manager, health probe, and HTTP client
├── frontend/                  # React 18 + TypeScript + Tailwind CSS application
│   ├── dist/index.html        # Compiled standalone desktop UI bundle
│   ├── package.json           # Frontend dependencies & build scripts
│   ├── tailwind.config.js     # Tailwind CSS configuration
│   └── src/                   # React components, pages, and Wails bridge
├── sidecar/                   # Python DirectML sidecar microservice
│   ├── server.py              # Starlette ASGI API server (port 8000)
│   └── directml/              # DirectX 12 hardware acceleration modules
│       ├── engine.py          # Device telemetry & CPU fallback
│       ├── embeddings.py      # Semantic vector cosine similarity
│       └── whisper_stt.py     # Speech analytics & STAR framework scoring
├── agents/                    # Autonomous multi-agent pipeline
│   ├── base_agent.py
│   ├── company_intel_agent.py
│   ├── feedback_agent.py
│   ├── fit_analyzer.py
│   ├── jd_analyzer.py
│   ├── micro_curriculum_agent.py
│   ├── online_test_agent.py
│   ├── question_bank.py
│   └── resume_reviewer.py
├── orchestrator/              # Master pipeline orchestrator
│   └── orchestrator.py
├── utils/                     # Relational persistence & scoring algorithms
│   ├── api_quota_manager.py
│   ├── database.py
│   ├── pdf_exporter.py
│   └── speech_analytics.py
├── docs/                      # Enterprise documentation suite (.md & .docx)
│   ├── BUSINESS_CASE.md / .docx
│   ├── KT_DOCUMENT.md / .docx
│   ├── PROJECT_LOG.md / .docx
│   ├── PROJECT_STATUS.md / .docx
│   └── TECH_ARCHITECTURE.md / .docx
├── data/                      # Local persistence & session state
│   ├── interviewiq.db
│   └── sessions/
├── tests/                     # 87 automated unit & integration tests
└── requirements.txt           # Python dependencies
```

---

## 👥 Developer Attribution
- **Developed by Nitish & Jeevana**
- Capstone Project for MBA Digital Transformation (DT) Curriculum
- Powered by Go, Wails v2, React, Tailwind CSS, Python DirectML, and Google Gemini
