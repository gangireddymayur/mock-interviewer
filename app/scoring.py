"""Scoring each answer against a rubric, then a summary report (LLM as a judge).

Each answer gets four 1-5 scores (relevance, depth, specificity, clarity) plus feedback and a stronger
example answer. The overall score is the average of all criteria, shown out of 100.

The judge is told never to invent experience in the "better answer", because a coaching tool that
puts made-up achievements in someone's mouth teaches them to exaggerate.
Whether these scores match a human's judgment is measured in evals/ (see evals/README.md).
"""
import ast
import os
import re

from .llm import OLLAMA_URL, get_llm
from .modes import get_mode
from .schemas import AnswerScore, Report

CRITERIA = ("relevance", "depth", "specificity", "clarity")
SCORER_MODEL = os.environ.get("SCORER_MODEL")  # optional: a stronger model just for scoring

RUBRIC = """Score the candidate's answer from 1 to 5 on each criterion:
- relevance: does it answer the question that was asked?
- depth: does it explain how and why (reasoning, trade-offs), not just name things?
- specificity: concrete examples, numbers, named tools or decisions?
- clarity: is it structured and easy to follow?
Anchors (use the whole scale):
- 1 = missing: empty, "I don't know", or off-topic. Use 1 ONLY for these.
- 2 = weak: on topic but vague or very thin.
- 3 = solid: answers the question with some concrete detail; what a typical good candidate says.
- 4 = strong: clear, specific, explains reasoning.
- 5 = excellent: everything in 4 plus trade-offs, numbers or lessons learned.
The interview mode only changes expectations for depth: {mode_hint}"""

WARM_UP_NOTE = (
    "This is the warm-up question ('tell me about yourself'). Grade it as an introduction: relevance = it "
    "describes their background and recent work; specificity = it names concrete work, projects or results; "
    "depth = it connects that work to what they are good at. A short, clear, specific introduction is a 3 or 4."
)


def _llm(temperature: float):
    if SCORER_MODEL:
        from langchain_ollama import ChatOllama

        return ChatOllama(model=SCORER_MODEL, base_url=OLLAMA_URL, temperature=temperature, reasoning=False, num_ctx=8192)
    return get_llm(temperature)


NO_INVENTING = (
    "For better_answer: rewrite THEIR answer to be stronger, in first person, using only facts from their answer "
    "and the PROFILE below, plus general technical knowledge. If a good answer needs an example they didn't give, "
    "write a placeholder in square brackets like [a time you fixed a failed import]. Never present experience, "
    "projects, customers or numbers that are not in the answer or the profile as facts: in testing, the judge "
    "invented work the candidate never did, which would teach people to exaggerate."
)


def code_check(answer: str) -> str:
    """For coding answers: does the submitted Python parse? (A real check, given to the judge as a fact.)"""
    m = re.search(r"```[a-z+]*\n(.*?)```", answer, re.S)
    code = m.group(1) if m else answer
    lines = [ln for ln in code.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    try:
        ast.parse(code)
        return f"Python syntax check: OK ({len(lines)} lines of code)."
    except SyntaxError as e:
        return f"Python syntax check: FAILED at line {e.lineno}: {e.msg}."


CODE_NOTE = (
    "This is a coding answer: code (language given below), possibly followed by the candidate's spoken explanation. relevance = "
    "does the code solve the task; depth = edge cases, reasoning and complexity; specificity = correct, concrete "
    "code rather than pseudo-code; clarity = readable code and explanation. Trace the code on the example in the "
    "task. A syntax error caps relevance at 3. In better_answer, show a short corrected solution in the same language."
)


def score_turn(turn: dict, job_text: str, mode: str, profile_text: str = "") -> dict:
    if len(turn["answer"].split()) < 3:
        return {c: 1 for c in CRITERIA} | {
            "strengths": "No real answer was given.",
            "improve": "Even when unsure, say what you do know and how you would find out.",
            "better_answer": "",
        }
    hint = {"easy": "expect basics", "standard": "expect practical detail", "hard": "expect senior-level depth"}.get(
        mode, "expect practical detail"
    )
    system = "You are a fair, experienced interviewer grading one answer. " + RUBRIC.format(mode_hint=hint)
    if turn.get("topic") == "Introduction":
        system += "\n" + WARM_UP_NOTE
    system += "\n" + NO_INVENTING
    extra = ""
    if turn.get("format") == "code":
        system += "\n" + CODE_NOTE
        lang = turn.get("language") or "Python"
        extra = f"\n\nLanguage: {lang}." + ("\n" + code_check(turn["answer"]) if lang == "Python" else " (no automatic syntax check for this language)")
    out = _llm(0.0).with_structured_output(AnswerScore).invoke(
        [
            ("system", system),
            (
                "user",
                f"ROLE:\n{job_text[:1500]}\n\nPROFILE (the candidate's real background):\n{profile_text[:2500] or '(not given)'}"
                f"\n\nQUESTION ({turn['topic']}): {turn['question']}\n\nANSWER: {turn['answer']}{extra}",
            ),
        ]
    )
    return out.model_dump()


def overall(scores: list[dict]) -> int:
    values = [s[c] for s in scores for c in CRITERIA]
    return round(sum(values) / len(values) * 20) if values else 0


def build_report(turns: list[dict], scores: list[dict], job_text: str, mode: str) -> dict:
    lines = []
    for t, s in zip(turns, scores):
        avg = sum(s[c] for c in CRITERIA) / len(CRITERIA)
        lines.append(f"[{t['topic']}] Q: {t['question']}\nA: {t['answer'][:600]}\nScore {avg:.1f}/5. Improve: {s['improve']}")
    out = _llm(0.2).with_structured_output(Report).invoke(
        [
            (
                "system",
                "You are an interview coach writing a short, honest report for the candidate. Speak to them as "
                "'you'. Base everything on the transcript and scores; don't praise what isn't there.",
            ),
            (
                "user",
                f"ROLE:\n{job_text[:1500]}\nMODE: {get_mode(mode)['label']}\n\nTRANSCRIPT WITH SCORES:\n" + "\n\n".join(lines),
            ),
        ]
    )
    report = out.model_dump()
    # the model was asked for 2-3 sentences but wrote 7 in testing; keep the summary short in code
    sentences = re.split(r"(?<=[.!?])\s+", report["summary"].strip())
    report["summary"] = " ".join(sentences[:3])
    for key in ("strengths", "focus_areas", "next_steps"):
        report[key] = report[key][:4]
    return report


def score_interview(turns: list[dict], job_text: str, mode: str, progress=None, profile_text: str = "") -> dict:
    # One answer at a time: running them in parallel gave no speed-up, because local Ollama on this Mac
    # serves one request at a time (8 answers took 54 s one by one and 66 s in parallel).
    scores = []
    for i, t in enumerate(turns):
        if progress:
            progress(i, len(turns))
        scores.append(score_turn(t, job_text, mode, profile_text))
    if progress:
        progress(len(turns), len(turns))
    report = build_report(turns, scores, job_text, mode) if turns else {
        "summary": "The interview ended before any answers were given.",
        "strengths": [],
        "focus_areas": [],
        "next_steps": ["Start a new interview and answer at least a few questions."],
    }
    return {"score": overall(scores), "scores": scores, "report": report}
