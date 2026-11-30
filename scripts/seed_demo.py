"""Fill the app with demo interviews, for screenshots and the promo video.

All companies are fictional and every row's id starts with "demo", so the demo data never mixes with real
interviews and can be removed in one go.

    .venv/bin/python scripts/seed_demo.py           add 24 demo interviews (replaces earlier demo rows)
    .venv/bin/python scripts/seed_demo.py --clear   remove all demo interviews
"""
import json
import random
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import db  # noqa: E402

random.seed(7)

ROLES = [  # (title, fictional company, level, must-have skills)
    ("Backend Engineer", "Lumen Pay", "mid", ["Python", "PostgreSQL", "REST APIs"]),
    ("Machine Learning Engineer", "Northwind Health", "mid", ["PyTorch", "Model evaluation", "Python"]),
    ("AI Engineer", "Quill Labs", "mid", ["LLMs", "RAG", "Agents"]),
    ("Senior Android Developer", "Tapline", "senior", ["Kotlin", "Jetpack Compose", "Releases"]),
    ("Data Engineer", "Orbit Logistics", "mid", ["SQL", "Pipelines", "Airflow"]),
    ("Full-Stack Engineer", "Brightdesk", "mid", ["React", "Node.js", "TypeScript"]),
    ("Platform Engineer", "Cirrus Cloud", "senior", ["Kubernetes", "AWS", "CI/CD"]),
    ("iOS Developer", "Kitefin", "junior", ["Swift", "UIKit", "App Store releases"]),
]
PRESETS = [("easy", "Easy"), ("standard", "Standard"), ("standard", "Backend deep dive"), ("hard", "Hard"),
           ("standard", "Coding warm-up"), ("hard", "System design focus")]

ANSWERS = {
    "strong": [
        "I'd start by measuring where the time goes with the query plan, then add a composite index on the filter "
        "and sort columns. I'd check it on a copy of production data first and compare timings before and after, "
        "because an index also slows down writes.",
        "In my last project we had exactly this. I split the problem into retrieval and generation, labelled the "
        "right passage for each test question and measured each part separately, which showed most failures were "
        "retrieval, so we fixed chunking first.",
        "I'd roll it out in stages: shadow mode first to compare latency and errors on real traffic, then a canary "
        "at five percent with automatic rollback thresholds, and only then increase it, keeping the old version warm.",
    ],
    "solid": [
        "I would add an index on the columns we filter by and use pagination so large results don't load at once. "
        "Then I'd test it with realistic data.",
        "I'd write unit tests for the main cases and a few edge cases like empty input, and run them in CI on every push.",
        "I'd ask the customer what problem they're trying to solve, write down the main requirements and agree on them "
        "before building the first version.",
    ],
    "weak": [
        "I would look at the code and try to fix whatever is wrong.",
        "I think I would use a database for that and make it fast.",
        "I haven't done that before, but I would search online for the best way.",
    ],
}
FEEDBACK = {
    "strong": ("Clear, specific and you explained the trade-off.", "Add one number from a real result to make it stick."),
    "solid": ("You answered the question with a sensible approach.", "Explain why you chose this approach and what you'd watch out for."),
    "weak": ("You stayed on topic.", "Give a concrete first step and an example from your own work."),
}
CODE = '''def count_status_codes(lines):
    counts = {}
    for line in lines:
        parts = line.split()
        if len(parts) < 2:
            continue
        code = parts[-1]
        counts[code] = counts.get(code, 0) + 1
    return counts'''
REPORT = {
    "strengths": ["You structure answers clearly: approach first, then details.", "Your examples come from real projects.",
                  "You mention trade-offs without being asked.", "You stay calm when a follow-up challenges your answer."],
    "focus": ["Add numbers: latency, accuracy or scale from your real work.", "Go one level deeper on why, not just what.",
              "In system design, start from requirements before components.", "Keep answers under two minutes."],
    "next": ["Practise three system design questions out loud this week.", "Prepare a 60-second story for each project on your resume.",
             "Redo this interview in Hard mode.", "Write down one measured result for every project."],
}


def answer_for(quality: str, kind: str) -> str:
    if kind == "coding":
        extra = "" if quality == "weak" else "\n\nExplanation: one pass over the lines with a dictionary, so it's linear time."
        return f"```python\n{CODE}\n```{extra}"
    return random.choice(ANSWERS[quality])


def scores_for(quality: str) -> dict:
    base = {"strong": 4.4, "solid": 3.4, "weak": 2.0}[quality]
    s = {c: max(1, min(5, round(base + random.uniform(-0.7, 0.7)))) for c in ("relevance", "depth", "specificity", "clarity")}
    good, fix = FEEDBACK[quality]
    return s | {"strengths": good, "improve": fix, "better_answer": "" if quality == "strong" else
                "A stronger answer names the first concrete step, explains why, and adds one result from [a project where you did this]."}


def main() -> None:
    db.init()
    con = sqlite3.connect(db.DB_PATH)
    con.execute("DELETE FROM interviews WHERE id LIKE 'demo%'")
    con.commit()
    if "--clear" in sys.argv:
        print("Demo interviews removed.")
        return
    bank = json.loads((ROOT / "data" / "question_bank.json").read_text())
    profile = json.loads((ROOT / "samples" / "profile.json").read_text())
    now = datetime.now(timezone.utc)
    n = 24
    for i in range(n):
        title, company, level, must = ROLES[i % len(ROLES)]
        mode, preset = PRESETS[i % len(PRESETS)]
        progress = i / (n - 1)  # scores improve over the weeks of practice
        when = now - timedelta(days=round((1 - progress) * 34), hours=random.randint(1, 10))
        p_strong = 0.15 + 0.55 * progress
        turns, scores = [], []
        topics = random.sample(bank, k=random.randint(4, 6))
        for j, q in enumerate(topics):
            r = random.random()
            quality = "strong" if r < p_strong else "solid" if r < p_strong + 0.45 else "weak"
            kind = "coding" if j == 2 and preset in ("Coding warm-up", "Backend deep dive", "Standard") else "spoken"
            question = ("Write a Python function that counts how many log lines have each HTTP status code."
                        if kind == "coding" else q["question"])
            topic = "Python: count status codes" if kind == "coding" else q["topic"]
            turns.append({"topic": topic, "kind": "main", "question": question, "answer": answer_for(quality, kind),
                          "format": "code" if kind == "coding" else "spoken", "language": "Python" if kind == "coding" else ""})
            scores.append(scores_for(quality))
        values = [s[c] for s in scores for c in ("relevance", "depth", "specificity", "clarity")]
        score = round(sum(values) / len(values) * 20)
        report = {
            "summary": f"{'A strong' if score >= 75 else 'A solid' if score >= 55 else 'A mixed'} interview for {title}. "
                       f"{'Your answers were specific and well reasoned.' if score >= 75 else 'Your answers were on topic; adding depth and real numbers is the next step.'}",
            "strengths": random.sample(REPORT["strengths"], 2),
            "focus_areas": random.sample(REPORT["focus"], 2),
            "next_steps": random.sample(REPORT["next"], 2),
        }
        job = {"title": title, "company": company, "level": level, "summary": f"Demo role at {company} (fictional).",
               "must_have": must, "nice_to_have": [], "responsibilities": [], "interview_focus": []}
        iid = f"demo{i:02d}{random.randint(1000, 9999)}"
        con.execute(
            "INSERT INTO interviews (id, created_at, mode, job_title, company, status, profile_json, job_json, turns_json, "
            "result_json, score, preset, settings_json) VALUES (?, ?, ?, ?, ?, 'done', ?, ?, ?, ?, ?, ?, ?)",
            (iid, when.isoformat(timespec="seconds"), mode, title, company, json.dumps(profile), json.dumps(job),
             json.dumps(turns), json.dumps({"score": score, "scores": scores, "report": report}), score, preset,
             json.dumps({"label": preset})),
        )
    con.commit()
    print(f"Added {n} demo interviews (fictional companies). Remove them with --clear.")


if __name__ == "__main__":
    main()
