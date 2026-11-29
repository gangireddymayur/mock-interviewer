"""Take an interview in the terminal (no server needed).

    .venv/bin/python scripts/interview.py                       uses the sample job and resume
    .venv/bin/python scripts/interview.py job.txt resume.txt    uses your own files
"""
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph.types import Command  # noqa: E402

from app.graph import build_graph  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def main() -> None:
    job_file = Path(sys.argv[1]) if len(sys.argv) > 1 else SAMPLES / "job_ai_ml_engineer.txt"
    resume_file = Path(sys.argv[2]) if len(sys.argv) > 2 else SAMPLES / "resume.txt"
    graph = build_graph()
    config = {"configurable": {"thread_id": uuid.uuid4().hex}}

    print("Planning the interview...\n")
    result = graph.invoke({"job": job_file.read_text(), "resume": resume_file.read_text()}, config)
    print("Topics:", ", ".join(graph.get_state(config).values["topics"]), "\n")
    while result.get("__interrupt__"):
        q = result["__interrupt__"][0].value
        label = "Follow-up" if q["kind"] == "follow_up" else f"Q{q['number']} · {q['topic']}"
        print(f"[{label}]\n{q['question']}\n")
        answer = input("Your answer > ").strip()
        print()
        result = graph.invoke(Command(resume=answer), config)
    print(f"Interview finished: {len(result['turns'])} questions.")


if __name__ == "__main__":
    main()
