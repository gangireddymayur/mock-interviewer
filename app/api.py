"""HTTP API and web server.

    GET  /                                  the web app (web/)
    GET  /api/health                        model, voice and speech-to-text status
    GET  /api/modes                         Easy / Standard / Hard settings
    POST /api/resume                        upload a PDF or text resume -> structured profile (saved)
    GET  /api/resume/latest                 the last saved profile
    PUT  /api/resume/latest                 save an edited profile
    POST /api/job                           job description text -> structured job
    POST /api/interviews                    start: profile + job + mode -> first question
    POST /api/interviews/{id}/answer        an answer -> the next question, or done
    POST /api/interviews/{id}/end           end early and score what was answered
    GET  /api/interviews                    history
    GET  /api/interviews/{id}               one interview: transcript, scores, report
    DELETE /api/interviews/{id}
    POST /api/stt                           audio -> text (local Whisper)
    GET  /api/tts?text=...                  text -> speech (Mac voice), WAV

Run:  .venv/bin/uvicorn app.api:app --port 8000
"""
import sqlite3
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from . import db, voice
from .extract import clean, job_text, parse_job, parse_resume, pdf_to_text, profile_text
from .graph import build_graph
from .llm import get_llm
from .schemas import Hint, Tip
from .llm import MODEL, OLLAMA_URL
from .modes import MODES, normalize, public_modes
from .questions import warm_up as warm_questions
from .scoring import score_interview

ROOT = Path(__file__).resolve().parents[1]
(ROOT / "data").mkdir(exist_ok=True)
graph = build_graph(SqliteSaver(sqlite3.connect(ROOT / "data" / "checkpoints.db", check_same_thread=False)))


def _check_ollama() -> None:
    """Say clearly at startup if the models aren't reachable, instead of failing on the first request."""
    try:
        names = [m["name"] for m in httpx.get(f"{OLLAMA_URL}/api/tags", timeout=3).json().get("models", [])]
    except Exception:
        print(f"\n  ! Ollama isn't reachable at {OLLAMA_URL}. Start it (open the Ollama app, or run `ollama serve`)."
              "\n    See Troubleshooting in the README.\n", flush=True)
        return
    for need in (MODEL, "nomic-embed-text"):
        if not any(n == need or n.startswith(need + ":") or n.startswith(need) for n in names):
            print(f"\n  ! The model '{need}' isn't downloaded yet. Run:  ollama pull {need}\n", flush=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    _check_ollama()
    voice.warm_up()  # load Whisper in the background so the first answer isn't slow
    voice.warm_up_voice()
    threading.Thread(target=warm_questions, daemon=True).start()
    yield


app = FastAPI(title="Mock Interviewer", lifespan=lifespan)


# ---------- inputs ----------


class JobRequest(BaseModel):
    text: str = Field(min_length=40)


class StartRequest(BaseModel):
    profile: dict
    job: dict
    mode: str = "standard"  # the base preset
    settings: dict | None = None  # custom overrides (see modes.normalize); None = the preset as is


class AnswerRequest(BaseModel):
    answer: str = ""


def _config(iid: str) -> dict:
    return {"configurable": {"thread_id": iid}}


# ---------- status ----------


@app.get("/api/health")
def health() -> dict:
    try:
        tags = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=2).json()
        models = [m["name"] for m in tags.get("models", [])]
        ollama = True
    except Exception:
        models, ollama = [], False
    return {
        "ollama": ollama,
        "model": MODEL,
        "model_ready": any(m.startswith(MODEL) for m in models),
        "server_voice": voice.tts_available(),
        "voice_engine": voice.engine(),
        "voice_name": voice.VOICES.get(voice.VOICE, (voice.MAC_VOICE,))[0] if voice.engine() == "kokoro" else voice.MAC_VOICE,
        "default_voice": voice.VOICE,
        "speech_to_text": voice.WHISPER_SIZE,
    }


@app.get("/api/modes")
def modes() -> dict:
    return public_modes()


# ---------- resume and job ----------


@app.post("/api/resume")
async def upload_resume(file: UploadFile = File(...)) -> dict:
    data = await file.read()
    if len(data) > 5_000_000:
        raise HTTPException(413, "That file is over 5 MB.")
    name = (file.filename or "").lower()
    try:
        text = pdf_to_text(data) if name.endswith(".pdf") or data[:4] == b"%PDF" else clean(data.decode("utf-8", "ignore"))
    except Exception:
        raise HTTPException(400, "Couldn't read that file. Try a PDF or a .txt resume.")
    if len(text) < 200:
        raise HTTPException(400, "Couldn't find enough text in that file. If it's a scanned PDF, upload a text version.")
    profile = parse_resume(text).model_dump()
    db.save_profile(profile)
    return {"profile": profile, "chars": len(text)}


@app.get("/api/resume/latest")
def latest_resume() -> dict:
    p = db.latest_profile()
    if not p:
        raise HTTPException(404, "No saved resume yet")
    return {"profile": p, "updated_at": db.latest_profile_time()}


@app.get("/api/stats")
def stats() -> dict:
    """Numbers for the dashboard, from all scored interviews."""
    done = db.finished()
    crit = {c: [] for c in ("relevance", "depth", "specificity", "clarity")}
    by_topic: dict[str, list[float]] = {}
    for d in done:
        scores = d["result"].get("scores", [])
        row = db.get(d["id"]) or {}
        for turn, s in zip(row.get("turns") or [], scores):
            for c in crit:
                crit[c].append(s[c])
            if turn.get("topic") != "Introduction":
                by_topic.setdefault(turn["topic"], []).append(sum(s[c] for c in crit) / 4)
    avg = lambda v: round(sum(v) / len(v), 2) if v else None  # noqa: E731
    topics = sorted(((t, avg(v)) for t, v in by_topic.items()), key=lambda x: x[1])
    latest = done[-1] if done else None
    return {
        "interviews": len(db.list_all()),
        "scored": len(done),
        "average": round(sum(d["score"] for d in done) / len(done)) if done else None,
        "best": max((d["score"] for d in done), default=None),
        "answers": len(crit["relevance"]),
        "trend": [{"id": d["id"], "date": d["created_at"], "score": d["score"], "mode": d["mode"], "title": d["job_title"]} for d in done[-12:]],
        "criteria": {c: avg(v) for c, v in crit.items()},
        "by_mode": {m: sum(1 for d in done if d["mode"] == m) for m in MODES},
        # weakest from the bottom half, strongest from the top half, so a topic never shows in both lists
        "weakest_topics": topics[: min(10, (len(topics) + 1) // 2)],  # the page shows about 5, then scrolls
        "strongest_topics": topics[(len(topics) + 1) // 2 :][::-1][:10],
        "latest_focus": (latest or {}).get("result", {}).get("report", {}).get("focus_areas", []),
    }


@app.put("/api/resume/latest")
def save_resume(body: dict) -> dict:
    db.save_profile(body.get("profile", body))
    return {"ok": True}


@app.post("/api/job")
def understand_job(req: JobRequest) -> dict:
    return {"job": parse_job(clean(req.text)).model_dump()}


# ---------- interviews ----------


def _next_or_done(iid: str, result: dict) -> dict:
    pending = result.get("__interrupt__")
    if pending:
        return {"id": iid, "done": False, **pending[0].value}
    _finish(iid)
    return {"id": iid, "done": True}


def _finish(iid: str) -> None:
    """Save the transcript and score it in the background."""
    state = graph.get_state(_config(iid)).values
    turns = [t for t in state.get("turns", []) if t.get("answer")]
    db.update(iid, status="scoring", turns_json=turns)
    row = db.get(iid)
    job, prof = job_text(row["job"]), profile_text(row["profile"] or {})

    def progress(done: int, total: int) -> None:
        db.update(iid, result_json={"progress": done, "total": total})

    def work():
        try:
            result = score_interview(turns, job, state.get("mode", "standard"), progress, prof)
            db.update(iid, status="done", result_json=result, score=result["score"])
        except Exception as e:  # keep the transcript even if scoring fails
            db.update(iid, status="failed", result_json={"error": str(e)})

    threading.Thread(target=work, daemon=True).start()


@app.post("/api/interviews")
def start(req: StartRequest) -> dict:
    if req.mode not in MODES:
        raise HTTPException(400, "Unknown mode")
    settings = normalize(req.settings, req.mode)
    iid = uuid.uuid4().hex[:12]
    db.create_interview(iid, settings["difficulty"], req.profile, req.job, settings)
    result = graph.invoke(
        {
            "job_text": job_text(req.job),
            "profile_text": profile_text(req.profile),
            "candidate_name": (req.profile.get("name") or "").split(" ")[0],
            "mode": settings["difficulty"],
            "settings": settings,
        },
        _config(iid),
    )
    out = _next_or_done(iid, result)
    out["settings"] = _public_settings(settings)
    return out


def _public_settings(s: dict) -> dict:
    return {k: s[k] for k in ("label", "difficulty", "tone", "topics", "followups", "answer_seconds", "warm_up", "hints",
                              "practice_feedback", "coding_language")}


@app.post("/api/interviews/{iid}/answer")
def answer(iid: str, req: AnswerRequest) -> dict:
    row = db.get(iid)
    if not row:
        raise HTTPException(404, "No interview with that id")
    if row["status"] != "in_progress":
        raise HTTPException(409, "This interview has already finished")
    result = graph.invoke(Command(resume=req.answer), _config(iid))
    turns = graph.get_state(_config(iid)).values.get("turns", [])
    db.update(iid, turns_json=turns)  # history stays current
    out = _next_or_done(iid, result)
    settings = graph.get_state(_config(iid)).values.get("settings") or {}
    if settings.get("practice_feedback") and turns and len(turns[-1]["answer"].split()) >= 4:
        out["tip"] = _coach_tip(turns[-1])  # practice mode: a short tip after each answer
    return out


def _coach_tip(turn: dict) -> str:
    try:
        r = get_llm(0.3).with_structured_output(Tip).invoke([
            ("system", "You are a kind interview coach giving one short tip after a practice answer. Speak to the candidate as 'you'. "
                       "Do not score. Say what to add or do differently, in one sentence."),
            ("user", f"Question: {turn['question']}\nAnswer ({'code' if turn.get('format') == 'code' else 'spoken'}): {turn['answer'][:1500]}"
                     + ("\nFor code, the tip is about edge cases, naming, complexity or testing the code, not about the task itself." if turn.get("format") == "code" else "")),
        ])
        return r.tip.strip()
    except Exception:
        return ""


@app.post("/api/interviews/{iid}/hint")
def hint(iid: str) -> dict:
    """A short nudge for the current question, without giving the answer (setting: hints)."""
    row = db.get(iid)
    if not row or row["status"] != "in_progress":
        raise HTTPException(404, "No interview in progress with that id")
    snapshot = graph.get_state(_config(iid))
    pending = [i.value for task in snapshot.tasks for i in task.interrupts]
    if not pending:
        raise HTTPException(409, "No question is waiting")
    q = pending[0]
    r = get_llm(0.4).with_structured_output(Hint).invoke([
        ("system", "You are an interviewer giving a hint to a candidate who is stuck. Give one short nudge that helps them start "
                   "(a direction, a first step or a concept to think about). Never give the answer or the solution."),
        ("user", f"Question: {q['question']}"),
    ])
    return {"hint": r.hint.strip()}


@app.post("/api/interviews/{iid}/end")
def end_early(iid: str) -> dict:
    row = db.get(iid)
    if not row:
        raise HTTPException(404, "No interview with that id")
    if row["status"] == "in_progress":
        _finish(iid)
    return {"id": iid, "done": True}


@app.get("/api/interviews/{iid}/current")
def current_question(iid: str) -> dict:
    """The question waiting for an answer, so the interview room can resume after a page refresh."""
    row = db.get(iid)
    if not row:
        raise HTTPException(404, "No interview with that id")
    if row["status"] != "in_progress":
        return {"id": iid, "done": True}
    snapshot = graph.get_state(_config(iid))
    pending = [i.value for task in snapshot.tasks for i in task.interrupts]
    if not pending:
        return {"id": iid, "done": True}
    settings = snapshot.values.get("settings") or normalize(None, row["mode"])
    return {
        "id": iid,
        "done": False,
        **pending[0],
        "settings": _public_settings(settings),
        "job_title": row["job_title"],
    }


@app.post("/api/interviews/{iid}/rescore")
def rescore(iid: str) -> dict:
    """Score a finished interview again (for example after the scoring rules improved)."""
    row = db.get(iid)
    if not row:
        raise HTTPException(404, "No interview with that id")
    if row["status"] in ("in_progress", "scoring"):
        raise HTTPException(409, "This interview isn't finished yet")
    _finish(iid)
    return {"id": iid, "status": "scoring"}


@app.get("/api/interviews")
def history() -> list[dict]:
    return db.list_all()


@app.get("/api/interviews/{iid}")
def interview(iid: str) -> dict:
    row = db.get(iid)
    if not row:
        raise HTTPException(404, "No interview with that id")
    return row


@app.delete("/api/interviews/{iid}")
def remove(iid: str) -> dict:
    db.delete(iid)
    return {"ok": True}


# ---------- voice ----------


@app.post("/api/stt")
async def speech_to_text(file: UploadFile = File(...)) -> dict:
    data = await file.read()
    if not data:
        return {"text": ""}
    suffix = Path(file.filename or "a.webm").suffix or ".webm"
    return {"text": voice.transcribe(data, suffix)}


@app.get("/api/voices")
def voices() -> dict:
    return {"engine": voice.engine(), "default": voice.VOICE,
            "voices": [{"id": k, "name": v[0], "description": v[1]} for k, v in voice.VOICES.items()] if voice.engine() == "kokoro" else []}


@app.get("/api/tts")
def text_to_speech(text: str, voice_id: str | None = None):
    if not text.strip() or len(text) > 1000:
        raise HTTPException(400, "Text must be 1 to 1000 characters")
    path = voice.speak_to_file(text, voice_id)
    if not path:
        raise HTTPException(501, "No server voice on this system; the browser voice will be used")
    return FileResponse(path, media_type="audio/wav")


# ---------- web app ----------


@app.middleware("http")
async def no_stale_pages(request, call_next):
    """Always revalidate the web files, so a changed app.js or styles.css shows up on a normal reload
    (without this, the browser kept showing the previous version after an update)."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
