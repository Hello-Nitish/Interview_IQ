# 🎯 InterviewIQ — AI Placement & Interview Preparation Platform

> *Don't Practice Questions. Experience the Interview.*

[![Desktop](https://img.shields.io/badge/Desktop-Go%20%2B%20Wails%20v2-00ADD8.svg)](https://wails.io)
[![Frontend](https://img.shields.io/badge/Frontend-React%2018%20%7C%20TypeScript%20%7C%20Tailwind-38B2AC.svg)](https://react.dev)
[![Sidecar](https://img.shields.io/badge/Sidecar-Python%20DirectML-FFD43B.svg)](https://github.com/microsoft/DirectML)
[![Hardware](https://img.shields.io/badge/Acceleration-DirectX%2012%20DirectML-76B900.svg)](https://github.com/microsoft/DirectML)
[![AI-Model](https://img.shields.io/badge/LLM-Gemini%20Cascade%20(2.5%20Flash)-4285F4.svg)](https://aistudio.google.com/)
[![CI](https://github.com/Hello-Nitish/Interview_IQ/actions/workflows/ci.yml/badge.svg)](https://github.com/Hello-Nitish/Interview_IQ/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<p align="center">
  <img src=".github/readme/hero.svg" width="100%" alt="InterviewIQ: a resume and a job description flow into a fit analysis, then a readiness score and a 7-day plan." />
</p>

---

## 📖 Executive Summary
**InterviewIQ** is a multi-agent AI placement coach built for candidates preparing for campus and lateral hiring drives. Developed as a capstone project for the **MBA Digital Transformation (DT)** curriculum by **Nitish & Jeevana**, InterviewIQ moves past static question banks and blind ATS scanners. It combines multi-dimensional candidate evaluation, simulated interview practice and closed-loop diagnostic feedback.

The platform is built on a **Go + Wails v2 + React 18 + TypeScript + Tailwind CSS** desktop architecture, backed by a local **Python DirectML Sidecar** microservice for on-device speech transcription, semantic embeddings and agent orchestration.

### At a glance

| | |
| :--- | :--- |
| **Platform** | Windows 10/11 desktop app |
| **Core tech** | Go, Python, React, Google Gemini |
| **Runs on** | Your machine, with a Gemini API key for the AI features |
| **Status** | Capstone project. See the [open issues](https://github.com/Hello-Nitish/Interview_IQ/issues) |

---

## 📑 Table of Contents

- [The 6-Step Preparation Pipeline](#-the-6-step-preparation-pipeline)
- [Modern Architecture Overview](#️-modern-architecture-overview)
- [Quick Start Guide](#-quick-start-guide)
- [Automated Tests](#-automated-tests)
- [Limitations](#-limitations)
- [Repository Structure](#-repository-structure)
- [Contributing](#-contributing)
- [License](#-license)
- [Developer Attribution](#-developer-attribution)

---

## 🔄 The 6-Step Preparation Pipeline

<img src=".github/readme/pipeline.svg" width="100%" alt="The six steps: onboard, fit analysis, questions, test and voice, readiness, 7-day plan." />

The cards above light up in order. Each step feeds the next, and the details are below.

1. **Step 1: Resume & Job Description Onboarding with Multi-Agent Semantic Synthesis**
   - Ingests candidate resumes and job descriptions with automated validation and heuristic fallbacks.
   - Real-time pipeline tracker showing progress across profile ingestion, JD extraction, company intelligence retrieval, fit calculation, question formulation and 30-MCQ test synthesis.
   - Dynamic Gemini model discovery with a Tier 1/2/3 cascade (`gemini-2.5-flash` → `gemini-2.0-flash` → `gemini-1.5-flash` → `gemini-1.5-pro`) and a proactive token-bucket rate limiter (≤12 RPM cooldown).

2. **Step 2: Strategic Fit Analysis & Formal Recommendation Engine**
   - 4-column requirements matrix mapping candidate skills to role benchmarks: Direct Match, Adjacent Skills, Critical Gaps and Foundational.
   - Technical capability matching formula: $\text{Match \%} = \frac{\text{Matched Skills}}{\text{Total Skills}} \times 100$.
   - Leadership DNA cards for target companies (Amazon, Google, McKinsey, Goldman Sachs, Microsoft).
   - One-click **Strategic Fit Report PDF** export using ReportLab vector graphics.

3. **Step 3: Targeted Question Bank with 100% Coverage Checklist**
   - Tailored questions across 5 dimensions: Resume Challenges, Technical Deep-Dives, Scenario Problem Solving, Behavioral STAR Probes and Gap Defenses.
   - Filterable categories: Core Technical, Behavioral (STAR), System Design and Live Coding.

4. **Step 4: Timed 30-MCQ Online Test & DirectML Voice Interview Simulator**
   - 30-minute timed exam with 30 scenario-based MCQs mapped to role capabilities.
   - Anti-cheating safeguards: window focus/blur detection, a live alert HUD and option shuffle invariance.
   - DirectML Whisper speech simulator with a live HTML5 Canvas waveform visualizer.
   - Real-time speech analytics: WPM pacing, filler-word detection (*um, like, actually, basically*) and STAR framework scoring.

5. **Step 5: Longitudinal Diagnostic Matrix & Composite Readiness Scoring**
   - Readiness formula: $\text{Readiness} = 0.45 \times \text{FitScore} + 0.55 \times \text{TestScore}$.
   - Priority remediation callouts for the candidate's verified gap areas.
   - One-click generation of a multi-page **Candidate Placement Dossier PDF**.

6. **Step 6: Dynamic 7-Day Personalized Micro-Curriculum & Curated Resource Library**
   - A 7-day schedule: high-priority gaps on Days 1–3, medium gaps on Days 4–5, targeted question drills on Day 6 and a mock exam dress rehearsal on Day 7.
   - Curated library of free learning resources, with checklist progress saved to SQLite.

---

## 🔬 Inside the test, the score and the plan

### Timed test and voice simulator

<img src=".github/readme/test.svg" width="100%" alt="A 30-minute exam ring, a live voice waveform and analytics chips for pacing, filler words and STAR score." />

The exam runs for 30 minutes with 30 scenario-based questions. Alongside it, the voice simulator tracks speaking pace (words per minute), filler words and STAR-framework structure, and a focus-loss alert flags when the exam window loses attention.

### How readiness is scored

<img src=".github/readme/readiness.svg" width="100%" alt="Readiness formula animation: 0.45 times fit score plus 0.55 times test score, with example values." />

Readiness blends the fit score (how well the resume matches the role) with the test score, weighted 45% and 55%. The numbers in the animation are examples that explain the formula, not real results.

### The 7-day plan

<img src=".github/readme/plan.svg" width="100%" alt="Seven day tiles: days 1 to 3 high-priority gaps, days 4 and 5 medium gaps, day 6 drills, day 7 mock exam." />

Days 1 to 3 go to the highest-priority gaps, days 4 and 5 to medium gaps, day 6 to targeted question drills and day 7 to a mock-exam dress rehearsal.

---

## 🏛️ Modern Architecture Overview

<img src=".github/readme/architecture.svg" width="100%" alt="Architecture: React UI, Go and Wails supervisor, Python sidecar, Google Gemini and SQLite." />

The React interface talks to a local Python sidecar over HTTP with a bearer token. A Go and Wails supervisor launches the sidecar and checks its health. The sidecar runs embeddings, speech analytics and the multi-agent orchestrator, calls Google Gemini and stores results in SQLite.

<details>
<summary>Mermaid version of the diagram</summary>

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

</details>

---

## 🚀 Quick Start Guide

### Prerequisites

| Requirement | Notes |
| :--- | :--- |
| **Windows 10 or 11** | WebView2 runtime is needed for the desktop window |
| **Python 3** | Used by the sidecar. The launcher finds it in `.venv` or on PATH |
| **Google Gemini API key** | Free key from [Google AI Studio](https://aistudio.google.com/). See `.env.example` for the settings the app reads |
| **Go, Wails CLI, Node.js, PyInstaller** | Only needed if you build the desktop app from source |

### Direct-Click Launcher (Windows)
Double-click `launch.bat` in the project root, or run it from a terminal:
```cmd
launch.bat
```
`launch.bat` automatically:
1. Detects Python in `.venv` or on the system PATH.
2. Starts the Python DirectML Sidecar in the background on port 8000.
3. Checks readiness via `/health`.
4. Opens the app in standalone window mode through Microsoft Edge (`--app=http://127.0.0.1:8000`) or Chrome.

<img src=".github/readme/start.svg" width="100%" alt="Illustrative terminal: launch.bat finds Python, starts the sidecar, checks health and opens the app." />

### Desktop app (Windows)
Build it from the project folder. You need Go, the Wails CLI, Node.js and `pip install pyinstaller`.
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
`265afbd362067cba84363806e807128e47e1c1f0874e2a192c2be94683b6935a`.
A packaged app keeps its data in `%LOCALAPPDATA%\InterviewIQ`. Scanned-PDF OCR is left out unless you
build with `--with-ocr`. A better engine, OCRia-nano, is used first when installed: `pip install liteparse`, then
`lit models pull ocria-nano`. For a release build that reads scans, run `python scripts/build_sidecar.py --with-ocria`
(adds about 100 MB). The OCRia-nano model is licensed for research and education use; this project is for student
research and not commercial. Its licence and `THIRD_PARTY_NOTICES.txt` are installed in the app folder.

For a Windows installer, also install [NSIS](https://nsis.sourceforge.io/) and put `makensis` on PATH:
```powershell
wails build -nsis
```
`build/bin/InterviewIQ-amd64-installer.exe` installs for the current user, without administrator rights, into `%LOCALAPPDATA%\Programs\InterviewIQ`. Uninstalling keeps your data in `%LOCALAPPDATA%\InterviewIQ` and clears the app's window profile, including a remembered API key.

---

## 🧪 Automated Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```
```powershell
go test ./...
```
Tests use throwaway databases and run without a Gemini key. CI (`.github/workflows/ci.yml`) also rebuilds the stylesheet, audits the HTML sinks and runs security scans.

---

## ⚠️ Limitations

- **Windows only.** The launcher, desktop build and installer target Windows.
- **Gemini rate limits.** AI features are paced to about 12 requests per minute, so large batches take time.
- **Unsigned build.** Windows SmartScreen warns on first run until the app is code-signed.
- **Scanned-PDF OCR** is available only in builds made with `--with-ocr`.

Planned work and known issues are tracked in the [issue tracker](https://github.com/Hello-Nitish/Interview_IQ/issues).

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
├── docs/                      # Project documentation (Markdown and Word)
│   ├── BUSINESS_CASE.md / .docx
│   ├── KT_DOCUMENT.md / .docx
│   ├── PROJECT_LOG.md / .docx
│   ├── PROJECT_STATUS.md / .docx
│   └── TECH_ARCHITECTURE.md / .docx
├── data/                      # Local persistence & session state
│   ├── interviewiq.db
│   └── sessions/
├── tests/                     # Automated unit & integration tests
└── requirements.txt           # Python dependencies
```

---

## 🤝 Contributing

Found a bug or have an idea? Please [open an issue](https://github.com/Hello-Nitish/Interview_IQ/issues) first so we can discuss it before you send a pull request.

---

## 📄 License

Released under the [MIT License](LICENSE).

---

## 👥 Developer Attribution
- **Developed by Nitish & Jeevana**
- Capstone Project for MBA Digital Transformation (DT) Curriculum
- Powered by Go, Wails v2, React, Tailwind CSS, Python DirectML and Google Gemini
