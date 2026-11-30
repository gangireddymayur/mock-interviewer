<div align="center">

<a href="https://gangireddymayur.github.io/mock-interviewer/"><img src="docs/media/thumbnail.jpg" width="92%" alt="Play the demo video: Mock Interviewer, an AI that interviews you, out loud" /></a>

# Mock Interviewer

**An AI that interviews you, out loud, for the job you actually want, and runs entirely on your own computer.**

Upload your resume, paste a job description, and talk. It asks real questions for that role, follows up on what
you said, gives coding tasks in an editor, and scores every answer with a stronger version to learn from.

[![checks](https://github.com/gangireddymayur/mock-interviewer/actions/workflows/checks.yml/badge.svg)](https://github.com/gangireddymayur/mock-interviewer/actions/workflows/checks.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)
![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/agent-LangGraph-1c3c3c)
![LlamaIndex](https://img.shields.io/badge/retrieval-LlamaIndex-7c3aed)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![Ollama](https://img.shields.io/badge/models-Ollama%20%C2%B7%20Qwen3-000000?logo=ollama&logoColor=white)

**[▶ Watch the 55-second demo](https://gangireddymayur.github.io/mock-interviewer/)** · [Install](#install) · [How to use it](#how-to-use-it) · [Troubleshooting](#troubleshooting) · [How it works](#how-it-works)

</div>

---

## Why

Practising for interviews alone is hard: no one asks you follow-ups, and no one tells you what you got wrong.
Mock Interviewer plays the interviewer. It speaks, listens, adapts to your answers and gives honest feedback,
and because everything runs locally, your resume and answers never leave your computer.

## Features

| | |
|---|---|
| 🎙️ **Voice interview** | A natural neural voice asks each question; you answer out loud and it transcribes locally with Whisper. Typing is always available as a fallback. |
| 🔁 **Real follow-ups** | It decides after every answer whether to dig deeper or move on, and reacts briefly before the next question. If you go quiet, it checks in and offers to repeat the question or give a hint. |
| 📄 **Built from your resume** | Upload a PDF; it becomes an editable profile. Questions are about your real projects, and it never assumes experience you don't have ("how *would* you…"). |
| 🎯 **Built for the job** | Paste any job description; it extracts the level, must-haves and what an interviewer would probe. |
| 💻 **Coding questions** | Short tasks in a code editor (Python, JavaScript, TypeScript, Java, Go, SQL, Kotlin, C++), with a syntax check for Python. |
| ⚙️ **Your rules** | Easy, Standard and Hard presets, or your own: 20 question types, number of topics, follow-ups, time per answer, the interviewer's manner, focus areas, hints and a practice mode with coaching tips. |
| 📊 **Honest feedback** | A score out of 100; every answer rated 1–5 on relevance, depth, specificity and clarity, with a strength, what to improve and a stronger answer written only from facts you gave. |
| 📈 **Progress** | Every interview is saved and searchable, with your score trend, averages per criterion, and your weakest and strongest topics. |
| 🔒 **Private** | Models run through Ollama on your machine. No account, no cloud, no data sent anywhere. |

## Install

### What you need

| | Minimum | Recommended |
|---|---|---|
| **Memory (RAM)** | 8 GB (uses the smaller `qwen3:4b` model) | 16 GB or more (`qwen3:8b`) |
| **Disk space** | about 5 GB | about 8 GB |
| **System** | macOS 12+, Windows 10/11, or Linux | Apple Silicon Mac, or a PC with an NVIDIA GPU |
| **Browser** | Chrome, Edge or Safari | Chrome (best microphone support) |

The installer checks your memory and picks the right model by itself.

### macOS and Linux

Open **Terminal** and run:

```bash
git clone https://github.com/gangireddymayur/mock-interviewer.git
cd mock-interviewer
./install.sh
```

Then start it any time with:

```bash
./start.sh
```

It opens **http://127.0.0.1:8000** in your browser. Press `Ctrl+C` in the terminal to stop it.

<details>
<summary><b>What does install.sh do?</b></summary>

1. Checks you have Python 3.11 or newer.
2. Checks for **Ollama** (the program that runs the AI models). If it's missing, it offers to install it
   (Homebrew on macOS, the official script on Linux) and starts it.
3. Picks the model for your memory (`qwen3:8b` with 16 GB+, otherwise `qwen3:4b`), downloads it and the small
   `nomic-embed-text` model, and saves the choice in `.env`.
4. Creates a Python environment in `.venv` and installs the packages.
5. Downloads the natural interviewer voice (about 120 MB).

It's safe to run again: it skips anything already done. Use `./install.sh --small` to force the smaller model.
</details>

### Windows

1. Install **Git** from [git-scm.com](https://git-scm.com/download/win), or click **Code → Download ZIP** on this page and unzip it.
2. Open the `mock-interviewer` folder and **double-click `install.bat`**. It installs Python and Ollama with
   `winget` if they're missing (it asks first), downloads the models and the voice, and sets everything up.
3. **Double-click `start.bat`** to start the app. It opens **http://127.0.0.1:8000** in your browser. Close the window to stop it.

> The Windows scripts mirror the macOS installer but haven't been tested on a Windows machine yet. If
> something goes wrong, the [manual install](#manual-install) always works, and please
> [open an issue](https://github.com/gangireddymayur/mock-interviewer/issues).

### Docker

```bash
docker compose up --build
```

The first start downloads the models (about 5 GB) automatically, then open **http://localhost:8000**.

- Smaller model: `MODEL=qwen3:4b docker compose up --build`
- **NVIDIA GPU** (Windows/Linux): uncomment the `deploy` block in `docker-compose.yml` for much faster answers.
- **Mac:** Docker can't use the Mac's GPU, so Ollama in Docker is slow. Install the Ollama app instead, pull the
  models in it, and run only the app container:
  `OLLAMA_HOST=http://host.docker.internal:11434 docker compose up --build --no-deps app`

> The Docker setup is written but hasn't been run yet (no Docker on the development machine).

### Manual install

<details>
<summary>Step by step, on any system</summary>

1. Install **Python 3.11+** from [python.org](https://www.python.org/downloads/) (Windows: tick *Add python.exe to PATH*).
2. Install **Ollama** from [ollama.com/download](https://ollama.com/download) and open it once.
3. Download the models:
   ```bash
   ollama pull qwen3:8b            # or qwen3:4b with less than 16 GB of memory
   ollama pull nomic-embed-text
   ```
4. Set up Python and the voice:
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt          # Windows: .venv\Scripts\pip install -r requirements.txt
   bash scripts/get_voice.sh                           # Windows: run install.bat, or download the two files listed in the script into data\models
   ```
5. If you chose `qwen3:4b`, create a file named `.env` in the project folder containing `MODEL=qwen3:4b`.
6. Start it:
   ```bash
   .venv/bin/uvicorn app.api:app --port 8000           # Windows: .venv\Scripts\uvicorn app.api:app --port 8000
   ```
   and open **http://127.0.0.1:8000**.
</details>

### Check that everything works

On the **New interview → Interview setup** page, the *System check* card shows whether Ollama is running, the
model is downloaded, and which voice and speech-to-text are in use. The terminal also prints a clear message at
startup if Ollama or a model is missing.

## How to use it

**1. Add your resume.** Go to **Profile & resume** and upload a PDF. It's read into an editable profile: roles,
projects, skills and education. You only do this once.

<img src="docs/screenshots/profile.jpg" width="90%" alt="Profile & resume page with skills, experience and projects" />

**2. Paste the job.** Click **＋ New interview**, keep your saved resume, and paste a job description. It pulls out
the must-haves, the nice-to-haves and what an interviewer would probe.

<img src="docs/screenshots/job.jpg" width="90%" alt="The role: must-haves, nice-to-haves, responsibilities and what the interviewer will probe" />

**3. Choose how it goes.** Pick **Easy**, **Standard** or **Hard**, or click **Customise this interview** to choose
question types, topics, follow-ups, time per answer, coding language and more. Save it as your own preset in
**Settings**, where you can also pick the interviewer's voice.

<img src="docs/screenshots/customise.jpg" width="90%" alt="Customise panel with difficulty, manner, 20 question types and coding options" />

**4. Talk.** Click **Start interview** and allow the microphone. The interviewer asks; you answer out loud and click
**Done answering**. It follows up on what you said. Stuck? Use **Repeat question**, **Hint**, **Skip** or **Type instead**.

| It asks, and listens | It follows up on your answer | Coding questions open an editor |
|---|---|---|
| ![The interview room, listening](docs/screenshots/interview-room.jpg) | ![A follow-up question after the answer](docs/screenshots/follow-up.jpg) | ![A coding task with the solution typed in the editor](docs/screenshots/coding.jpg) |

**5. Read your report.** A few seconds after the last answer you get your score, what went well, what to work on,
and for every question: your answer, four scores, and a stronger answer.

| Overall score and summary | Question by question |
|---|---|
| ![Report with the score ring and summary](docs/screenshots/report.jpg) | ![Each answer with scores, strength, what to improve](docs/screenshots/report-answers.jpg) |

**6. Track your progress.** The **Dashboard** shows your trend and weakest topics; **Interviews** lists every
session, 10 per page, with search and a difficulty filter.

| Dashboard | Interviews |
|---|---|
| ![Dashboard with score trend and averages](docs/screenshots/dashboard.jpg) | ![Interview history with search and pages](docs/screenshots/interviews.jpg) |

> The screenshots and the demo video use demo interviews at fictional companies. To try the app with them:
> `.venv/bin/python scripts/seed_demo.py`, and remove them again with `--clear`.

## Troubleshooting

<details>
<summary><b>"Ollama isn't reachable" / the interview never starts</b></summary>

Ollama must be running. On macOS and Windows, open the **Ollama** app (it sits in the menu bar / system tray).
On Linux, run `ollama serve` in another terminal. Check it by opening http://127.0.0.1:11434 in a browser: it
should say *Ollama is running*.
</details>

<details>
<summary><b>"The model 'qwen3:8b' isn't downloaded yet"</b></summary>

Run `ollama pull qwen3:8b` (or the model named in the message) and `ollama pull nomic-embed-text`.
`ollama list` shows what's downloaded.
</details>

<details>
<summary><b>Answers take a long time, or the computer gets hot</b></summary>

- The first question after starting is slower while the model loads into memory.
- With less than 16 GB of memory, use the smaller model: run `./install.sh --small` (Windows: `install.bat -Small`),
  or put `MODEL=qwen3:4b` in the `.env` file and restart.
- Close other heavy apps. On a PC, an NVIDIA GPU makes a big difference.
</details>

<details>
<summary><b>The microphone doesn't work</b></summary>

- Use Chrome or Edge, and open the app at `http://127.0.0.1:8000` or `http://localhost:8000` (browsers only allow
  the microphone on these addresses or HTTPS).
- Click the lock/tune icon in the address bar and set **Microphone → Allow**, then reload.
- macOS: **System Settings → Privacy & Security → Microphone** → turn on your browser.
- Windows: **Settings → Privacy & security → Microphone** → allow apps and your browser.
- You can always click **Type instead**.
</details>

<details>
<summary><b>The voice sounds robotic, or there's no voice</b></summary>

The natural voice model is missing. Run `bash scripts/get_voice.sh` (Windows: run `install.bat` again), restart
the app, and choose a voice in **Settings**. Without it the app falls back to the computer's or browser's voice.
</details>

<details>
<summary><b>"Address already in use" / port 8000 is busy</b></summary>

Start on another port: `PORT=8001 ./start.sh` (Windows PowerShell: `$env:PORT=8001; .\start.ps1`), then open http://127.0.0.1:8001.
</details>

<details>
<summary><b>Windows: "running scripts is disabled on this system"</b></summary>

Use the `.bat` files: they run the PowerShell scripts without changing your settings. Or run
`powershell -ExecutionPolicy Bypass -File install.ps1`.
</details>

<details>
<summary><b>Windows: "python" or "ollama" is not recognised right after installing</b></summary>

Close the window and run `install.bat` again: newly installed programs are only on the PATH in new windows.
</details>

<details>
<summary><b>Installing the Python packages fails</b></summary>

Use Python 3.12 (the newest Python versions sometimes don't have every package ready yet), delete the `.venv`
folder, and run the installer again.
</details>

<details>
<summary><b>My resume upload gives an empty or wrong profile</b></summary>

The PDF needs real text (a scanned image won't work). Export it again from Word or Google Docs as PDF, or click
**Edit** on the profile page and fix it by hand.
</details>

<details>
<summary><b>The page looks old after an update</b></summary>

Hard-refresh the page: `Cmd+Shift+R` (Mac) or `Ctrl+Shift+R` (Windows/Linux).
</details>

<details>
<summary><b>Start completely fresh</b></summary>

Stop the app, then delete `data/app.db` and `data/checkpoints.db*` (your profile and interviews). The models and
the question bank stay.
</details>

## How it works

```mermaid
flowchart LR
    B[Browser<br/>web app, mic, editor] -- answers, audio --> API[FastAPI]
    API -- questions, voice --> B
    API --> G[LangGraph interview<br/>state machine]
    G --> L[Ollama · Qwen3<br/>questions, follow-ups, scoring]
    G --> Q[LlamaIndex<br/>question bank]
    API --> W[faster-whisper<br/>speech to text]
    API --> K[Kokoro<br/>neural voice]
    API --> D[(SQLite<br/>history + checkpoints)]
```

### The interview is a LangGraph state machine

```
START -> plan_topics -> write_question -> wait_for_answer -> decide --+--> write_question  (next topic)
                                             ^                        +--> wait_for_answer (follow-up)
                                             +------------------------+--> finish -> END
```

- **plan_topics**: an optional warm-up ("tell me about yourself"), then N topics spread over the chosen question
  types and focus areas: job requirements the resume doesn't clearly prove, the candidate's most relevant work,
  design tasks and behavioural questions. All settings are clamped to safe ranges on the server.
- **write_question**: one short question per topic. It retrieves similar questions from a question bank with
  **LlamaIndex** (local `nomic-embed-text` embeddings) as examples of the right style and difficulty. If the
  resume doesn't show a topic, it asks "how *would* you", never assuming experience.
- **wait_for_answer**: `interrupt()` pauses the graph until the answer arrives; a **SQLite checkpointer** saves
  the state after every step, so the interview room picks up the waiting question after a page refresh.
- **decide**: structured output (`{action, reason, follow_up_question}`) chooses to follow up or move on.
- **Rules in code, not in prompts**: follow-ups per topic come from the settings, very short answers move on
  without calling the model, and the warm-up never gets a follow-up.

### Scoring: an LLM judge with a rubric, and an evaluation of the judge

Each answer is scored 1–5 on four criteria with anchors (1 = missing, 3 = solid, 5 = excellent). The judge also
gets the candidate's real profile and must write the "stronger answer" **only from facts they gave**; anything
else becomes a `[placeholder]`. A coaching tool shouldn't teach people to exaggerate.

**Does the judge rank answers correctly?** `evals/run_eval.py` scores 24 answers to 8 questions, written to be
weak, solid and strong:

| Measure | Result |
|---|---|
| Pairs in the right order (strong > solid > weak) | **23 of 24 (96%)** |
| Spearman correlation with the designed level | **0.93** |
| Average judge score: weak / solid / strong | **1.6 / 3.5 / 4.3** out of 5 |

This checks ordering, not exact agreement with a human interviewer. Add your own scores in a `human` field and
the script reports that correlation too.

### Voice, fully local

- **Speaking**: **Kokoro**, a small neural voice model (82M parameters, ONNX) that runs on the CPU at about 10x
  real time, with 15 English voices in Settings and short natural pauses between sentences. Fallbacks: the Mac's
  `say` voice, then the browser's voice.
- **Listening**: the browser records WebM/Opus, the server decodes it with PyAV and transcribes it with
  **faster-whisper** (`base.en`, int8 on CPU): about 0.3 s for a short answer once loaded.

## What testing found (and fixed)

Every one of these came from running it, not from reading the code:

1. **It never followed up.** The model picked "follow up" but left the question empty, because the schema field had a default. Making it required fixed it.
2. **Questions came in twos and threes.** A one-question rule plus a code check.
3. **It assumed experience** ("how did you use LangGraph") that the resume didn't show. Now it asks "how would you".
4. **The judge gave a decent introduction 1/5** by grading it as a technical answer. Fixed with a warm-up rubric and score anchors.
5. **The "stronger answer" invented work** the candidate never did. Fixed by giving the judge the real profile and requiring placeholders.
6. **Question-bank retrieval put an off-topic hard question first** by sorting on level before relevance. Relevance now comes first.
7. **Speech-to-text crashed** because PyAV 19 rejects an option faster-whisper passes. The app now decodes audio itself.
8. **Parallel scoring wasn't faster** (54 s one by one vs 66 s in parallel): local Ollama serves one request at a time. The report shows live progress instead.
9. **Job parsing called the company "Remote"**, or copied in the job title. Filtered in code.

## Configuration

Set these as environment variables or in a `.env` file in the project folder:

| Setting | Default | |
|---|---|---|
| `MODEL` | `qwen3:8b` | the interviewer's model (`qwen3:4b` for less memory) |
| `SCORER_MODEL` | (same) | a stronger model just for scoring, e.g. `qwen3:14b` |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama on another machine or container |
| `WHISPER_MODEL` | `base.en` | `small.en` is more accurate, slower |
| `VOICE` | `af_heart` | the default Kokoro voice (changeable in Settings) |
| `MAC_VOICE` | `Isha (Premium)` | the macOS fallback voice when Kokoro isn't installed |
| `PORT` | `8000` | for `start.sh` / `start.bat` |

## For developers

```bash
python -m unittest discover -s tests                # fast checks, no models needed (also run in CI)
.venv/bin/python scripts/smoke_test.py standard     # a full interview through the API (needs Ollama)
.venv/bin/python evals/run_eval.py                  # how well the judge ranks answers (about 3 minutes)
.venv/bin/python scripts/interview.py               # a quick interview in the terminal
```

Deploying to AWS (ECS Fargate with an Ollama GPU instance) is described in [docs/DEPLOY_AWS.md](docs/DEPLOY_AWS.md).

| Path | What it does |
|---|---|
| `app/graph.py` | The interview as a LangGraph state machine |
| `app/extract.py` | Resume (PDF) → profile, job description → requirements |
| `app/questions.py` | Question bank search with LlamaIndex |
| `app/scoring.py` | Rubric scoring, the report, the "no invented experience" rule |
| `app/voice.py` | Kokoro neural voice, local Whisper speech-to-text |
| `app/db.py` | Saved profiles and interviews (SQLite) |
| `app/api.py` | FastAPI: resume, job, interviews, history, stats, voice, and serving the web app |
| `web/` | The web app (no build step) |
| `data/question_bank.json` | 67 example questions by topic and level |
| `evals/` | The judge evaluation |
| `install.sh` · `install.bat` · `docker-compose.yml` | Installers for macOS/Linux, Windows and Docker |

## Honest limits

- The scoring judge is an 8B local model. It ranks answers well (above), but its exact numbers are rough; trust the feedback more than the score.
- Voice answers were tested with recorded audio, not yet in long sessions with many different microphones.
- Windows and Docker installs are written but not yet tested on those platforms.
- No user accounts: it's built for one person on their own computer.
- The camera is a preview only; nothing about your face or video is analysed or saved.

## License

[MIT](LICENSE). Use it, change it, share it.

---

<div align="center">

**Designed and developed by [Mayur Gangireddy](https://github.com/gangireddymayur)**

If it helped you prepare, a ⭐ on the repo helps others find it.

</div>
