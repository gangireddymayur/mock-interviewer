"""Does the judge (scoring.py) rank answers the way an interviewer would?

evals/answers.jsonl holds 8 interview questions, each with three answers written on purpose to be
weak, solid and strong. A useful judge must score them in that order. We measure:

- ordering accuracy: for each question, are all three pairs in the right order
  (strong > solid > weak)? 24 pairs in total;
- Spearman correlation between the judge's score and the designed level (1, 2, 3);
- average score per level, which shows whether the scale is used sensibly.

This checks ordering, not exact agreement with a human; for that, add your own 1-5 scores in a
"human" field and the script also reports the correlation with them.

    .venv/bin/python evals/run_eval.py            (needs Ollama; about 3 minutes)
"""
import json
import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.scoring import CRITERIA, score_turn  # noqa: E402

HERE = Path(__file__).resolve().parent
LEVEL = {"weak": 1, "solid": 2, "strong": 3}
JOB = "Software engineer building data pipelines, APIs and LLM features (mid level)."


def spearman(x: list[float], y: list[float]) -> float:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1  # average rank for ties
            i = j + 1
        return r

    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sx = sum((a - mx) ** 2 for a in rx) ** 0.5
    sy = sum((b - my) ** 2 for b in ry) ** 0.5
    return cov / (sx * sy) if sx and sy else 0.0


def main() -> None:
    items = [json.loads(line) for line in (HERE / "answers.jsonl").read_text().splitlines() if line.strip()]
    results = []
    for it in items:
        s = score_turn({"topic": it["topic"], "question": it["question"], "answer": it["answer"]}, JOB, "standard")
        avg = sum(s[c] for c in CRITERIA) / len(CRITERIA)
        results.append({**it, "judge": avg})
        print(f"{it['id']:<16} {it['level']:<7} judge {avg:.2f}")

    by_q: dict[str, list[dict]] = {}
    for r in results:
        by_q.setdefault(r["question"], []).append(r)
    correct = total = 0
    for group in by_q.values():
        for a, b in combinations(group, 2):
            if LEVEL[a["level"]] == LEVEL[b["level"]]:
                continue
            hi, lo = (a, b) if LEVEL[a["level"]] > LEVEL[b["level"]] else (b, a)
            total += 1
            correct += hi["judge"] > lo["judge"]
    rho = spearman([r["judge"] for r in results], [LEVEL[r["level"]] for r in results])
    print(f"\nordering accuracy: {correct}/{total} pairs ({correct / total:.0%})")
    print(f"Spearman correlation with the designed level: {rho:.2f}")
    for lvl in LEVEL:
        v = [r["judge"] for r in results if r["level"] == lvl]
        print(f"average judge score for {lvl:<6}: {sum(v) / len(v):.2f} / 5")
    human = [r for r in results if "human" in r]
    if len(human) >= 5:
        print(f"Spearman correlation with your scores ({len(human)} answers): "
              f"{spearman([r['judge'] for r in human], [r['human'] for r in human]):.2f}")
    (HERE / "last_run.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
