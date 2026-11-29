"""The interview as a LangGraph state machine.

    START -> plan_topics -> write_question -> wait_for_answer -> decide --+--> write_question  (next topic)
                                                 ^                        +--> wait_for_answer (follow-up)
                                                 +------------------------+--> finish -> END

- plan_topics      picks 3-4 topics from the job description and the resume
- write_question   writes the main question for the current topic
- wait_for_answer  pauses the graph (interrupt) until the candidate answers
- decide           follow up on the answer, or move to the next topic
- finish           closes the interview

Rules live in code, not in the prompt: at most MAX_FOLLOWUPS follow-ups per topic, and a
very short answer moves on without asking the model. The model only writes questions and
makes the follow-up / move-on choice.
"""
import operator
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .llm import get_llm
from .schemas import Decision, Question, Topics

MAX_TOPICS = 4
MAX_FOLLOWUPS = 1  # per topic

INTERVIEWER = (
    "You are a friendly but rigorous technical interviewer. You ask one clear question at a time, "
    "in simple English, and you never answer for the candidate."
)


class InterviewState(TypedDict, total=False):
    job: str
    resume: str
    topics: list[str]
    topic_index: int
    followups_used: int
    current_question: str
    question_kind: str  # "main" or "follow_up"
    turns: Annotated[list[dict], operator.add]  # each node returns new turns; LangGraph appends them
    next: str  # where decide sends the graph
    done: bool


MAX_QUESTION_WORDS = 35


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


def plan_topics(state: InterviewState) -> dict:
    llm = get_llm(0.3).with_structured_output(Topics)
    out = llm.invoke(
        [
            ("system", INTERVIEWER),
            (
                "user",
                "Pick 4 topics for a 15-minute technical interview, most important first:\n"
                "- 2 topics from the JOB's requirements, choosing ones the resume does NOT clearly prove "
                "(for example a framework or cloud platform the job asks for), to test real gaps;\n"
                "- 2 topics about the candidate's own work on the resume that is most relevant to this job.\n"
                "Each topic is a short name of 2 to 6 words, like 'Agent orchestration with LangGraph'.\n\n"
                f"JOB DESCRIPTION:\n{state['job']}\n\nCANDIDATE RESUME:\n{state['resume']}",
            ),
        ]
    )
    topics = [t.strip() for t in out.topics if t.strip()][:MAX_TOPICS] or ["Background and experience"]
    return {"topics": topics, "topic_index": 0, "followups_used": 0, "turns": [], "done": False}


def write_question(state: InterviewState) -> dict:
    topic = state["topics"][state["topic_index"]]
    llm = get_llm(0.6).with_structured_output(Question)
    out = llm.invoke(
        [
            ("system", INTERVIEWER),
            (
                "user",
                f"Topic: {topic}\n\n"
                "Write the main question for this topic: exactly ONE question, one sentence, at most 30 words, "
                "the way a person would say it out loud. Make it specific to this job. If the resume shows "
                "related work, ask about that work. If the resume does NOT show this topic, never assume the "
                "candidate used it: ask how they would approach it or what they know about it. "
                "Don't repeat anything already asked.\n\n"
                f"JOB DESCRIPTION:\n{state['job']}\n\nRESUME:\n{state['resume']}\n\n"
                f"ALREADY ASKED:\n{_transcript(state.get('turns', []))}",
            ),
        ]
    )
    return {"current_question": _one_question(out.question), "question_kind": "main"}


def wait_for_answer(state: InterviewState) -> dict:
    # interrupt() stops the graph here and hands the question to whoever is running it (the API or
    # the terminal script). When they resume with Command(resume=answer), this node runs again from
    # the top and interrupt() returns the answer. That re-run is why the question is written in the
    # node before this one: generating it here would produce a different question on resume.
    answer = interrupt(
        {
            "question": state["current_question"],
            "topic": state["topics"][state["topic_index"]],
            "kind": state["question_kind"],
            "number": len(state.get("turns", [])) + 1,
        }
    )
    turn = {
        "topic": state["topics"][state["topic_index"]],
        "kind": state["question_kind"],
        "question": state["current_question"],
        "answer": str(answer).strip(),
    }
    return {"turns": [turn]}


def decide(state: InterviewState) -> dict:
    last = state["turns"][-1]
    next_topic = {
        "topic_index": state["topic_index"] + 1,
        "followups_used": 0,
        "next": "next_topic",
    }
    # code rules first: no endless follow-ups, and "I don't know" style answers move on
    if state["followups_used"] >= MAX_FOLLOWUPS or len(last["answer"].split()) < 4:
        return next_topic

    llm = get_llm(0.3).with_structured_output(Decision)
    out = llm.invoke(
        [
            ("system", INTERVIEWER),
            (
                "user",
                f"Topic: {last['topic']}\nQuestion: {last['question']}\nCandidate's answer: {last['answer']}\n\n"
                "Decide: follow_up if the answer is vague, skips the 'how' or 'why', or makes a claim worth "
                "checking (a number, a design choice, a trade-off), or does not answer the question that was "
                "asked. next_topic if it is complete and specific. A follow-up is exactly one short question "
                "(at most 30 words) that digs into something the candidate actually said.",
            ),
        ]
    )
    follow_up = _one_question(out.follow_up_question)
    if out.action == "follow_up" and follow_up:
        return {
            "current_question": follow_up,
            "question_kind": "follow_up",
            "followups_used": state["followups_used"] + 1,
            "next": "follow_up",
        }
    return next_topic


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
    # the checkpointer saves the state after every step, per interview (thread_id), so an interview can
    # pause for the candidate and continue later. In memory for now; a database later.
    return g.compile(checkpointer=checkpointer or InMemorySaver())
