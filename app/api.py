"""HTTP API for the interviewer.

    POST /interviews                 start: send the job description and resume, get the first question
    POST /interviews/{id}/answer     send an answer, get the next question (or "done")
    GET  /interviews/{id}            the transcript so far

Run:  .venv/bin/uvicorn app.api:app --reload
"""
import uuid

from fastapi import FastAPI, HTTPException
from langgraph.types import Command
from pydantic import BaseModel, Field

from .graph import build_graph

app = FastAPI(title="Mock Interviewer")
graph = build_graph()


class StartRequest(BaseModel):
    job: str = Field(min_length=20)
    resume: str = Field(min_length=20)


class AnswerRequest(BaseModel):
    answer: str


def _config(interview_id: str) -> dict:
    return {"configurable": {"thread_id": interview_id}}


def _exists(interview_id: str) -> bool:
    return bool(graph.get_state(_config(interview_id)).values)


def _reply(interview_id: str, result: dict) -> dict:
    """Turn the graph's result into the API response: the next question, or the end."""
    pending = result.get("__interrupt__")
    if pending:
        q = pending[0].value
        return {"id": interview_id, "done": False, **q}
    return {"id": interview_id, "done": True, "topics": result.get("topics", []), "turns": result.get("turns", [])}


@app.post("/interviews")
def start(req: StartRequest) -> dict:
    interview_id = uuid.uuid4().hex[:12]
    result = graph.invoke({"job": req.job, "resume": req.resume}, _config(interview_id))
    return _reply(interview_id, result)


@app.post("/interviews/{interview_id}/answer")
def answer(interview_id: str, req: AnswerRequest) -> dict:
    if not _exists(interview_id):
        raise HTTPException(404, "No interview with that id")
    snapshot = graph.get_state(_config(interview_id))
    if not snapshot.next:
        raise HTTPException(409, "This interview has already finished")
    result = graph.invoke(Command(resume=req.answer), _config(interview_id))
    return _reply(interview_id, result)


@app.get("/interviews/{interview_id}")
def transcript(interview_id: str) -> dict:
    if not _exists(interview_id):
        raise HTTPException(404, "No interview with that id")
    s = graph.get_state(_config(interview_id)).values
    return {"id": interview_id, "done": s.get("done", False), "topics": s.get("topics", []), "turns": s.get("turns", [])}
