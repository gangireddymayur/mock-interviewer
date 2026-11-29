"""The interview as a LangGraph state machine.

    START -> plan_topics -> write_question -> wait_for_answer -> decide --+--> write_question  (next topic)
                                                 ^                        +--> wait_for_answer (follow-up)
                                                 +------------------------+--> finish -> END

- plan_topics      a warm-up "tell me about yourself", then N topics from the job and the resume (N by mode)
- write_question   writes the main question for the current topic, using similar questions from the
                   LlamaIndex question bank as examples of the right style and level
- wait_for_answer  pauses the graph (interrupt) until the candidate answers
- decide           follow up on the answer, or move to the next topic
- finish           closes the interview (scoring runs separately, see scoring.py)

Rules live in code, not in the prompt: the number of follow-ups per topic comes from the mode, very short
answers move on without asking the model, and the warm-up question never gets a follow-up.
"""
import operator
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .llm import get_llm
from .modes import QUESTION_TYPES, normalize
from .questions import similar_questions
from .schemas import CodingTask, Decision, Question, Topics

WARM_UP = "Introduction"
INTERVIEWER = (
    "You are a technical interviewer. You ask one clear question at a time, in simple spoken English, "
    "and you never answer for the candidate."
)


class InterviewState(TypedDict, total=False):
    job_text: str
    profile_text: str
    candidate_name: str
    mode: str
    settings: dict  # full interview settings (preset or custom), see modes.normalize
    topics: list[str]
    topic_types: list[str]  # parallel to topics: technical, projects, system_design, behavioral, coding, intro
    topic_index: int
    followups_used: int
    current_question: str
    question_kind: str  # "main" or "follow_up"
    answer_format: str  # "spoken", or "code" for a coding task (the web page shows a code editor)
    starter_code: str
    turns: Annotated[list[dict], operator.add]  # nodes return new turns; LangGraph appends them
    next: str
    ack: str  # the interviewer's short reaction to the last answer, said before the next question
    done: bool


def _one_question(text: str) -> str:
    """Keep only the first question if the model packed several into one turn."""
    text = text.strip()
    if "?" in text:
        text = text[: text.index("?") + 1]
    return text


def _transcript(turns: list[dict], limit: int = 6) -> str:
    if not turns:
        return "(nothing yet)"
    return "\n".join(f"Q: {t['question']}\nA: {t['answer']}" for t in turns[-limit:])


def _settings(state: InterviewState) -> dict:
    return state.get("settings") or normalize(None, state.get("mode", "standard"))


def _style(state: InterviewState) -> str:
    s = _settings(state)
    return f"{INTERVIEWER} Difficulty: {s['difficulty']}. {s['style']}"


def plan_topics(state: InterviewState) -> dict:
    s = _settings(state)
    n = s["topics"]
    kinds = "\n".join(f"- {QUESTION_TYPES[t]}" for t in s["question_types"])
    focus = f"\nThe candidate asked to focus especially on: {s['focus']}. Include these where they fit the job.\n" if s["focus"] else ""
    llm = get_llm(0.3).with_structured_output(Topics)
    out = llm.invoke(
        [
            ("system", _style(state)),
            (
                "user",
                f"Pick exactly {n} topics for this interview, most important first, spread across these kinds "
                f"of questions:\n{kinds}\n"
                "For technical topics, prefer requirements of the JOB that the resume does NOT clearly prove (for example "
                "a framework or cloud platform the job asks for), to test real gaps. For project topics, pick the "
                "candidate's work that is most relevant to this job. Coding topics are named by the small exercise, like "
                "'Python: count words in a file'; include at most one coding topic unless coding is the only kind. "
                f"Behavioural topics are named by the skill, like 'Handling a disagreement'.{focus}\n"
                "Each topic is a short name of 2 to 6 words, like 'Agent orchestration with LangGraph'.\n\n"
                f"JOB:\n{state['job_text']}\n\nCANDIDATE:\n{state['profile_text']}",
            ),
        ]
    )
    picked, coding = [], 0
    only_coding = s["question_types"] == ["coding"]
    for t in out.topics:
        kind = t.type if t.type in s["question_types"] else s["question_types"][0]
        if not t.name.strip() or (kind == "coding" and coding >= 1 and not only_coding):
            continue  # the model sometimes asks for several coding tasks; one per interview is plenty
        coding += kind == "coding"
        picked.append((t.name.strip(), kind))
    picked = picked[:n] or [("Relevant experience", "projects")]
    intro = [(WARM_UP, "intro")] if s["warm_up"] else []
    return {
        "topics": [name for name, _ in intro + picked],
        "topic_types": [kind for _, kind in intro + picked],
        "topic_index": 0, "followups_used": 0, "turns": [], "done": False, "ack": "",
    }


def write_question(state: InterviewState) -> dict:
    topic = state["topics"][state["topic_index"]]
    types = state.get("topic_types") or []
    kind = types[state["topic_index"]] if state["topic_index"] < len(types) else "technical"
    if topic == WARM_UP:
        return {
            "current_question": "To start, could you tell me a little about yourself and what you've been working on recently?",
            "question_kind": "main", "answer_format": "spoken", "starter_code": "",
        }
    if kind == "coding":
        task = get_llm(0.5).with_structured_output(CodingTask).invoke(
            [
                ("system", _style(state)),
                (
                    "user",
                    f"Topic: {topic}\n\nWrite a short coding task for a live interview: the candidate writes ONE Python "
                    "function of about 10 to 15 lines in a few minutes, with no libraries beyond the standard library. "
                    "Make it relevant to this job if you can (data, APIs, text, files). Say it the way an interviewer "
                    "would out loud, including one small example of input and output.\n\n"
                    f"JOB:\n{state['job_text'][:1200]}\n\nALREADY ASKED:\n{_transcript(state.get('turns', []))}",
                ),
            ]
        )
        return {
            "current_question": task.question.strip(), "question_kind": "main",
            "answer_format": "code", "starter_code": _starter(task.starter_code),
        }
    mode = _settings(state)
    examples = similar_questions(topic, state["job_text"][:300], mode["bank_levels"])
    example_text = "\n".join(f"- {q}" for q in examples) or "(none)"
    llm = get_llm(0.6).with_structured_output(Question)
    out = llm.invoke(
        [
            ("system", _style(state)),
            (
                "user",
                f"Topic: {topic}\n\n"
                "Write the main question for this topic: exactly ONE question, one sentence, at most 30 words, "
                "the way a person would say it out loud. Make it specific to this job. If the candidate's profile "
                "shows related work, ask about that work. If it does NOT show this topic, never assume they used "
                "it: ask how they would approach it or what they know about it. For a behavioural topic, ask for a real "
                "example ('Tell me about a time...'). For a system design topic, give a concrete design task. "
                "Don't repeat anything already asked.\n\n"
                f"Examples of good questions on similar topics at this level (for style and difficulty; don't copy):\n"
                f"{example_text}\n\n"
                f"JOB:\n{state['job_text']}\n\nCANDIDATE:\n{state['profile_text']}\n\n"
                f"ALREADY ASKED:\n{_transcript(state.get('turns', []))}",
            ),
        ]
    )
    return {"current_question": _one_question(out.question), "question_kind": "main", "answer_format": "spoken", "starter_code": ""}


def wait_for_answer(state: InterviewState) -> dict:
    # interrupt() stops the graph and hands the question to the caller (the API). When the caller resumes
    # with Command(resume=answer), this node runs again from the top and interrupt() returns the answer.
    # That re-run is why the question is written in the node before this one.
    topics = state["topics"]
    answer = interrupt(
        {
            "question": state["current_question"],
            "topic": topics[state["topic_index"]],
            "kind": state["question_kind"],
            "number": len(state.get("turns", [])) + 1,
            "topic_number": state["topic_index"] + 1,
            "topic_count": len(topics),
            "ack": state.get("ack", ""),
            "answer_format": state.get("answer_format", "spoken"),
            "starter_code": state.get("starter_code", ""),
        }
    )
    turn = {
        "topic": topics[state["topic_index"]],
        "kind": state["question_kind"],
        "question": state["current_question"],
        "answer": str(answer).strip(),
        "format": state.get("answer_format", "spoken"),
    }
    return {"turns": [turn]}


def decide(state: InterviewState) -> dict:
    last = state["turns"][-1]
    max_followups = _settings(state)["followups"]
    next_topic = {"topic_index": state["topic_index"] + 1, "followups_used": 0, "next": "next_topic", "ack": "Thanks."}
    # code rules first, each with a fixed, neutral reaction (no model call needed)
    if last["topic"] == WARM_UP:
        return next_topic | {"ack": "Thanks for the introduction."}
    if len(last["answer"].split()) < 4:
        return next_topic | {"ack": "That's okay, let's move on."}
    if state["followups_used"] >= max_followups:
        return next_topic | {"ack": "Okay, thank you."}

    llm = get_llm(0.3).with_structured_output(Decision)
    out = llm.invoke(
        [
            ("system", _style(state)),
            (
                "user",
                f"Topic: {last['topic']}\nQuestion: {last['question']}\nCandidate's answer: {last['answer']}\n\n"
                "Decide: follow_up if the answer is vague, skips the 'how' or 'why', makes a claim worth checking "
                "(a number, a design choice, a trade-off), or does not answer the question asked. next_topic if it "
                "is complete and specific. A follow-up is exactly one short question (at most 30 words) that digs "
                "into something the candidate actually said. If the answer is code, a good follow-up asks about an "
                "edge case, the time complexity, or a bug you can see; it is answered by speaking, not more code.",
            ),
        ]
    )
    ack = _short_ack(out.acknowledgement)
    follow_up = _one_question(out.follow_up_question)
    if out.action == "follow_up" and follow_up:
        return {
            "ack": ack, "answer_format": "spoken", "starter_code": "",
            "current_question": follow_up,
            "question_kind": "follow_up",
            "followups_used": state["followups_used"] + 1,
            "next": "follow_up",
        }
    return next_topic | {"ack": ack}


def _starter(code: str) -> str:
    """Only the function signature and `pass`: in testing the model's starter code half-solved the task and
    wasn't valid Python (an empty loop). Built here so it is always valid and gives nothing away."""
    sig = next((ln.strip() for ln in code.splitlines() if ln.strip().startswith("def ") and ln.strip().endswith(":")), "")
    if not sig:
        sig = "def solution(data):"
    return f'{sig}\n    """Write your solution here."""\n    pass\n'


def _short_ack(text: str) -> str:
    """Keep the reaction short and neutral: one sentence, no question, no long praise."""
    text = (text or "").strip().split("?")[0].strip()
    first = text.split(". ")[0].strip()
    if not first or len(first.split()) > 12:
        return "Thanks."
    return first if first.endswith((".", "!")) else first + "."


def route(state: InterviewState) -> str:
    if state["next"] == "follow_up":
        return "wait_for_answer"
    if state["topic_index"] >= len(state["topics"]):
        return "finish"
    return "write_question"


def finish(state: InterviewState) -> dict:
    return {"done": True}


def build_graph(checkpointer=None):
    g = StateGraph(InterviewState)
    g.add_node("plan_topics", plan_topics)
    g.add_node("write_question", write_question)
    g.add_node("wait_for_answer", wait_for_answer)
    g.add_node("decide", decide)
    g.add_node("finish", finish)
    g.add_edge(START, "plan_topics")
    g.add_edge("plan_topics", "write_question")
    g.add_edge("write_question", "wait_for_answer")
    g.add_edge("wait_for_answer", "decide")
    g.add_conditional_edges("decide", route, ["wait_for_answer", "write_question", "finish"])
    g.add_edge("finish", END)
    # the checkpointer saves the state after every step, per interview (thread_id), so an interview can pause
    # for the candidate and continue later. The API passes a SQLite saver so interviews survive a restart.
    return g.compile(checkpointer=checkpointer or InMemorySaver())
