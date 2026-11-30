"""Take an interview in the terminal (no browser needed), with the same flow and scoring as the web app.

    .venv/bin/python scripts/interview.py                          your saved profile (or the sample), sample job, Standard
    .venv/bin/python scripts/interview.py --mode hard
    .venv/bin/python scripts/interview.py --job job.txt --resume resume.pdf

Type your answer and press Enter. An empty answer skips the question; type "end" to finish early.
"""
import argparse
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from langgraph.types import Command  # noqa: E402

from app import db  # noqa: E402
from app.extract import clean, job_text, parse_job, parse_resume, pdf_to_text, profile_text  # noqa: E402
from app.graph import build_graph  # noqa: E402
from app.modes import MODES  # noqa: E402
from app.scoring import CRITERIA, score_interview  # noqa: E402


def load_profile(path: str | None) -> dict:
    if path:
        data = Path(path).read_bytes()
        text = pdf_to_text(data) if path.lower().endswith(".pdf") else clean(data.decode("utf-8", "ignore"))
        print("Reading your resume (about 30 s)...")
        return parse_resume(text).model_dump()
    db.init()
    return db.latest_profile() or json.loads((ROOT / "samples" / "profile.json").read_text())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", default=str(ROOT / "samples" / "job_backend_engineer.txt"))
    ap.add_argument("--resume")
    ap.add_argument("--mode", default="standard", choices=list(MODES))
    args = ap.parse_args()

    profile = load_profile(args.resume)
    print("Reading the job description...")
    job = parse_job(clean(Path(args.job).read_text())).model_dump()
    graph = build_graph()
    config = {"configurable": {"thread_id": uuid.uuid4().hex}}

    print(f"\n{job['title']} · {MODES[args.mode]['label']} mode · planning the interview...\n")
    result = graph.invoke(
        {"job_text": job_text(job), "profile_text": profile_text(profile), "mode": args.mode,
         "candidate_name": (profile.get("name") or "").split(" ")[0]},
        config,
    )
    print("Topics:", ", ".join(graph.get_state(config).values["topics"]), "\n")
    while result.get("__interrupt__"):
        q = result["__interrupt__"][0].value
        label = "Follow-up" if q["kind"] == "follow_up" else f"Q{q['number']} · {q['topic']}"
        print(f"[{label}]\n{q['question']}\n")
        answer = input("Your answer > ").strip()
        print()
        if answer.lower() == "end":
            break
        result = graph.invoke(Command(resume=answer), config)

    turns = [t for t in graph.get_state(config).values.get("turns", []) if t.get("answer")]
    if not turns:
        print("No answers to score.")
        return
    print(f"Scoring {len(turns)} answers (about 6 s each)...\n")
    res = score_interview(turns, job_text(job), args.mode, profile_text=profile_text(profile))
    for i, (t, s) in enumerate(zip(turns, res["scores"]), 1):
        avg = sum(s[c] for c in CRITERIA) / len(CRITERIA)
        print(f"Q{i} [{avg:.1f}/5] {t['question']}")
        print("   " + "  ".join(f"{c} {s[c]}" for c in CRITERIA))
        print(f"   + {s['strengths']}\n   ~ {s['improve']}\n")
    rep = res["report"]
    print(f"OVERALL: {res['score']}/100\n{rep['summary']}\n")
    print("Focus areas:\n" + "\n".join(f" - {x}" for x in rep["focus_areas"]))


if __name__ == "__main__":
    main()
