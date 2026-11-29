<div align="center">

# Mock Interviewer

**An AI interviewer that runs on your own computer.** Upload your resume, paste a job description, and it
interviews you out loud: real questions for that role, follow-ups when an answer is vague, and a scored
report with a better answer for every question.

![LangGraph](https://img.shields.io/badge/agent-LangGraph-1c3c3c)
![LangChain](https://img.shields.io/badge/LLM-LangChain%20%C2%B7%20structured%20output-1c3c3c)
![LlamaIndex](https://img.shields.io/badge/retrieval-LlamaIndex-7c3aed)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![Ollama](https://img.shields.io/badge/models-Ollama%20%C2%B7%20qwen3-000000?logo=ollama&logoColor=white)
![Whisper](https://img.shields.io/badge/speech-local%20Whisper-4f46e5)

<img src="docs/screenshots/dashboard.png" width="88%" alt="Dashboard with score trend, average per criterion and topics to practise" />

</div>

---

## What it does

| | |
|---|---|
| **Profile & resume** | Upload a PDF. It's read into an editable profile: roles, projects, skills, education. |
| **Job description** | Paste any job post. It extracts the title, level, must-haves, nice-to-haves and what an interviewer would probe. |
| **Presets and custom interviews** | Easy, Standard and Hard built in, plus your own saved presets. Choose from **20 question types** in three groups (technical: concepts, coding, SQL, algorithms, system design, API design, debugging, testing, ML, LLMs and RAG, cloud, security, frontend and mobile; your projects; behavioural: teamwork, ownership, customers, situational, motivation, product sense), up to 12 topics, 0-3 follow-ups, time per answer, the interviewer's manner (friendly, neutral, tough), focus areas, hints and a practice mode with a coach tip after each answer. Any preset can be tweaked for a single interview. |
| **Coding exercises** | A short coding task (10-15 lines) in a code editor in the language you pick (Python, JavaScript, TypeScript, Java, Go, SQL, Kotlin, C++): number of tasks and minutes per task are settings. The microphone keeps listening so you can talk through your approach. Python answers get a real syntax check; the report shows your code and a stronger version. |
| **Interview room** | The AI speaks each question, you answer by voice (transcribed locally with Whisper; typing is the fallback), with a timer, a camera preview and progress. Before each new question it reacts briefly and neutrally ("Thanks, that's clear."), and if you go quiet for 15 seconds it checks in and offers to repeat the question. |
| **Report** | A score out of 100; per answer: relevance, depth, specificity and clarity (1–5), a strength, what to improve and a stronger answer. |
| **Dashboard and history** | Every interview is saved: score trend, averages per criterion, weakest and strongest topics, focus areas. |

Everything runs locally: the models through Ollama, speech-to-text with Whisper, and the voice is the Mac's
own. Your resume and answers never leave the computer.

| Which resume? | The interview room | The report |
|---|---|---|
| ![Choose the saved resume or upload a new one](docs/screenshots/which-resume.png) | ![The interview room: the AI circle, the question, timer and camera tile](docs/screenshots/interview-room.jpg) | ![Report with the overall score, strengths, focus areas and next steps](docs/screenshots/report.png) |

## How it works

### The interview is a LangGraph state machine

```
START -> plan_topics -> write_question -> wait_for_answer -> decide --+--> write_question  (next topic)
                                             ^                        +--> wait_for_answer (follow-up)
                                             +------------------------+--> finish -> END
```

- **plan_topics**: an optional warm-up ("tell me about yourself"), then N topics spread over the chosen question
  types and focus areas: job requirements the resume doesn't clearly prove, to test real gaps, the candidate's most
  relevant work, design tasks and behavioural questions. All settings are clamped to safe ranges on the server.
- **write_question**: one short question per topic. It retrieves similar questions from a question bank with
  **LlamaIndex** (local `nomic-embed-text` embeddings) as examples of the right style and difficulty. If the
  resume doesn't show a topic, it asks "how *would* you", never assuming experience.
- **wait_for_answer**: `interrupt()` pauses the graph until the answer arrives; a **SQLite checkpointer** saves
  the state after every step, so the interview room can pick up the waiting question after a page refresh.
- **decide**: structured output (`{action, reason, follow_up_question}`) chooses to follow up or move on.
- **Rules in code, not in prompts**: follow-ups per topic come from the mode, very short answers move on
  without calling the model, and the warm-up never gets a follow-up.

### Scoring: an LLM judge with a rubric, and an evaluation of the judge

Each answer is scored 1–5 on four criteria, with anchors (1 = missing, 3 = solid, 5 = excellent). The judge
also gets the candidate's real profile and must write the "stronger answer" **only from facts they gave**;
anything else becomes a `[placeholder]`.

**Does the judge rank answers correctly?** `evals/run_eval.py` scores 24 answers to 8 questions, written to be
weak, solid and strong:

| Measure | Result |
|---|---|
| Pairs in the right order (strong > solid > weak) | **23 of 24 (96%)** |
| Spearman correlation with the designed level | **0.93** |
| Average judge score: weak / solid / strong | **1.6 / 3.5 / 4.3** out of 5 |

This checks ordering, not exact agreement with a human interviewer. Add your own scores in a `human` field
and the script reports that correlation too.

### Voice, fully local

- **Speaking**: **Kokoro**, a small neural voice model (82M parameters, ONNX) that runs on the CPU at about 10x
  real time, with 15 English voices to choose from in Settings (with a sample button) and short natural pauses
  between sentences. It's far more natural than the Mac's built-in `say` voice, which stays as a fallback, then
  the browser's voice. Get the model once with `bash scripts/get_voice.sh` (about 120 MB).
- **Listening**: the browser records WebM/Opus, the server decodes it with PyAV and transcribes it with
  **faster-whisper** (`base.en`, int8 on CPU): about 0.3 s for a short answer once loaded.

## What testing found (and fixed)

Every one of these came from running it, not from reading the code:

1. **It never followed up.** The model picked "follow up" but left the question empty, because the schema field had a default. Making it required fixed it.
2. **Questions came in twos and threes.** A one-question rule plus a code check.
3. **It assumed experience** ("how did you use LangGraph") that the resume didn't show. Now it asks "how would you".
4. **The judge gave a decent introduction 1/5** by grading it as a technical answer about the job. Fixed with a warm-up rubric and score anchors.
5. **The "stronger answer" invented work** the candidate never did. Fixed by giving the judge the real profile and requiring placeholders; a coaching tool shouldn't teach people to exaggerate.
6. **Question-bank retrieval put an off-topic hard question first** by sorting on level before relevance. Relevance now comes first.
7. **Speech-to-text crashed** because PyAV 19 rejects an option faster-whisper passes. The app now decodes audio itself.
8. **Parallel scoring wasn't faster** (54 s one by one vs 66 s in parallel): local Ollama serves one request at a time. The report shows live progress instead.
9. **Job parsing called the company "Remote"**, or copied in the job title. Filtered in code.

## Run it

Needs Python 3.11+ and [Ollama](https://ollama.com).

```bash
ollama pull qwen3:8b
ollama pull nomic-embed-text

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
bash scripts/get_voice.sh                       # the natural interviewer voice (about 120 MB, optional)
.venv/bin/uvicorn app.api:app --port 8000
```

Open **http://127.0.0.1:8000**. Chrome is recommended for the microphone. Pick the interviewer's voice in Settings.

| Setting | Default | |
|---|---|---|
| `MODEL` | `qwen3:8b` | the interviewer's model |
| `SCORER_MODEL` | (same) | e.g. `qwen3:14b` for stricter scoring |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama on another machine or container |
| `WHISPER_MODEL` | `base.en` | `small.en` is more accurate, slower |
| `VOICE` | `af_heart` | the default Kokoro voice id (you can change it in Settings) |
| `MAC_VOICE` | `Isha (Premium)` | the fallback voice when Kokoro isn't installed (macOS) |

**Checks:**

```bash
.venv/bin/python scripts/smoke_test.py standard   # a full interview through the API, scoring, history
.venv/bin/python evals/run_eval.py                # how well the judge ranks answers (about 3 minutes)
.venv/bin/python scripts/interview.py             # a quick interview in the terminal
```

**Docker / AWS:** `docker compose up --build` runs the app plus Ollama; [docs/DEPLOY_AWS.md](docs/DEPLOY_AWS.md)
describes ECS Fargate with an Ollama GPU instance. Neither has been run yet (no Docker on the development machine).

## Project structure

| Path | What it does |
|---|---|
| `app/graph.py` | The interview as a LangGraph state machine |
| `app/extract.py` | Resume (PDF) → profile, job description → requirements |
| `app/questions.py` | Question bank search with LlamaIndex |
| `app/scoring.py` | Rubric scoring, the report, the "no invented experience" rule |
| `app/voice.py` | Kokoro neural voice (text-to-speech, Mac `say` fallback), local Whisper (speech-to-text) |
| `app/db.py` | Saved profiles and interviews (SQLite) |
| `app/api.py` | FastAPI: resume, job, interviews, history, stats, voice, and serving the web app |
| `web/` | The web app: dashboard, interviews, profile, settings, interview room, report (no build step) |
| `data/question_bank.json` | 67 example questions by topic and level |
| `evals/` | The judge evaluation |

## Honest limits

- The scoring judge is an 8B local model. It ranks answers well (above), but its exact numbers are rough; use the feedback more than the score.
- Voice answers through the web page were tested with recorded audio, not yet with a real microphone in a long session.
- No user accounts: it's built for one person on their own computer.
- The camera is a preview only; nothing about your face or video is analysed or saved.

---

<div align="center">

**Designed and developed by [Mayur Gangireddy](https://github.com/gangireddymayur)**

</div>
