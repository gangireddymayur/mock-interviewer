"""End-to-end check through the real API with prepared answers (needs Ollama running).

The answers mix detailed, vague and "I don't know" replies, to see that the interviewer follows up on
vague answers, moves on from complete ones and never asks more than one follow-up per topic.

    .venv/bin/python scripts/smoke_test.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.api import app  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
ANSWERS = [
    "I used an LLM with some tools to answer questions from the database.",  # vague -> expect a follow-up
    "The model only gets tools: schema lookup and a read-only SQL runner. Every query is validated, has a row "
    "limit and a timeout, and customer IDs are replaced by tokens on the server before the model sees them. "
    "Tokens are swapped back only in the final answer, so the model never sees real identifiers.",
    "I don't know.",  # too short -> move on without asking the model
    "I measured retrieval and generation separately: for each of 153 questions I labelled the passage that "
    "holds the answer, checked whether it was in the top 5 (94%), and sorted every wrong answer into "
    "retrieval misses or generation mistakes, including 29 questions that should be refused.",
    "I would use Docker and deploy it.",
    "Docker image, health check, deployed behind a load balancer with logs and alerts.",
    "Fine.",
    "Fine.",
]


def main() -> None:
    client = TestClient(app)
    t = time.time()
    r = client.post(
        "/interviews",
        json={"job": (SAMPLES / "job_ai_ml_engineer.txt").read_text(), "resume": (SAMPLES / "resume.txt").read_text()},
    ).json()
    print(f"start: {time.time() - t:.1f} s")
    i = 0
    while not r["done"]:
        label = "FOLLOW-UP" if r["kind"] == "follow_up" else f"Q{r['number']} [{r['topic']}]"
        a = ANSWERS[i % len(ANSWERS)]
        print(f"\n{label}: {r['question']}\n  -> {a[:90]}{'...' if len(a) > 90 else ''}")
        t = time.time()
        r = client.post(f"/interviews/{r['id']}/answer", json={"answer": a}).json()
        print(f"  ({time.time() - t:.1f} s)")
        i += 1
    turns = r["turns"]
    print(f"\nDONE: {len(turns)} turns over topics {r['topics']}")
    per_topic = {}
    for turn in turns:
        per_topic[turn["topic"]] = per_topic.get(turn["topic"], 0) + (turn["kind"] == "follow_up")
    assert all(v <= 1 for v in per_topic.values()), per_topic
    full = client.get(f"/interviews/{r['id']}").json()
    assert full["done"] and len(full["turns"]) == len(turns)
    assert client.post(f"/interviews/{r['id']}/answer", json={"answer": "x"}).status_code == 409
    assert client.post("/interviews/nope/answer", json={"answer": "x"}).status_code == 404
    print("checks passed: at most 1 follow-up per topic, transcript endpoint, 409 after finish, 404 for unknown id")


if __name__ == "__main__":
    main()
