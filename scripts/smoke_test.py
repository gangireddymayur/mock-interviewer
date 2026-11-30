"""End-to-end check through the real API (needs Ollama running): job understanding, an interview with
prepared answers, history, scoring and the report.

    .venv/bin/python scripts/smoke_test.py [easy|standard|hard]
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.api import app  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ANSWERS = [
    "I'm a software engineer working on mobile apps, backend services and LLM tools; lately an LLM data "
    "assistant and a RAG project.",
    "I used an LLM with some tools to answer questions from the database.",  # vague -> expect a follow-up
    "The model only gets tools: schema lookup and a read-only SQL runner. Every query is validated, has a row "
    "limit and a timeout, and customer IDs are replaced by tokens on the server before the model sees them.",
    "I don't know.",  # too short -> move on without asking the model
    "I measured retrieval and generation separately: for each of 153 questions I labelled the passage with the "
    "answer, checked if it was in the top 5 (94%), and sorted every wrong answer into retrieval or generation.",
    "I would use Docker and deploy it.",
    "Docker image with a health check, deployed on a managed container service behind a load balancer, with "
    "logs, alerts and a rollback to the previous image.",
]


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "standard"
    with TestClient(app) as client:  # runs startup (database, warm-ups)
        t = time.time()
        job = client.post("/api/job", json={"text": (ROOT / "samples/job_backend_engineer.txt").read_text()}).json()["job"]
        print(f"job understood in {time.time() - t:.1f} s: {job['title']} | company={job['company']!r} | level={job['level']}")
        profile = json.loads((ROOT / "samples/profile.json").read_text())

        t = time.time()
        r = client.post("/api/interviews", json={"profile": profile, "job": job, "mode": mode}).json()
        print(f"start ({mode}): {time.time() - t:.1f} s, settings {r['settings']}")
        iid, i = r["id"], 0
        while not r["done"]:
            label = "FOLLOW-UP" if r["kind"] == "follow_up" else f"Q{r['number']} [{r['topic']}]"
            a = ANSWERS[i % len(ANSWERS)]
            print(f"\n{label}: {r['question']}\n  -> {a[:80]}{'...' if len(a) > 80 else ''}")
            t = time.time()
            r = client.post(f"/api/interviews/{iid}/answer", json={"answer": a}).json()
            print(f"  ({time.time() - t:.1f} s)")
            i += 1

        t = time.time()
        while (row := client.get(f"/api/interviews/{iid}").json())["status"] == "scoring":
            time.sleep(2)
        print(f"\nscored in {time.time() - t:.0f} s -> status {row['status']}, score {row['score']}/100")
        assert row["status"] == "done", row.get("result")
        for turn, s in zip(row["turns"], row["result"]["scores"]):
            avg = sum(s[c] for c in ("relevance", "depth", "specificity", "clarity")) / 4
            print(f"  {avg:.2f}/5  {turn['answer'][:60]}")
        rep = row["result"]["report"]
        print("\nsummary:", rep["summary"], "\nfocus:", rep["focus_areas"])
        assert any(h["id"] == iid for h in client.get("/api/interviews").json())
        assert client.post(f"/api/interviews/{iid}/answer", json={"answer": "x"}).status_code == 409
        print("\nchecks passed: interview, scoring, report, history, 409 after finish")


if __name__ == "__main__":
    main()
