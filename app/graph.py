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
import re
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .llm import get_llm
from .modes import BEHAVIOURAL, QUESTION_TYPES, normalize
from .questions import similar_questions
from .schemas import CodingTask, Decision, Question, Topics

WARM_UP = "Introduction"
TYPE_HINTS = {
    "behavioral": "Ask for a real example ('Tell me about a time...') about teamwork or disagreement. ",
    "leadership": "Ask for a real example ('Tell me about a time...') where they took ownership or led something. ",
    "customer": "Ask for a real example ('Tell me about a time...') of working with a customer or stakeholder. ",
    "situational": "Describe a short realistic situation and ask 'What would you do?'. ",
    "motivation": "Ask why this role, this company or this field, in a conversational way. ",
    "product": "Give a small product scenario and ask how they would decide what to build or prioritise. ",
    "sql": "Ask them to explain in words how they would query or model something; they answer by speaking. ",
    "dsa": "Ask them to explain an approach and its time and space complexity out loud; they answer by speaking. ",
    "debugging": "Describe a concrete symptom (an error, a slow query, a failing deploy) and ask how they would find the cause. ",
    "testing": "Ask how they would test, review or structure something specific. ",
    "api_design": "Give a concrete API to design and ask about endpoints, errors, pagination or auth. ",
    "system_design": "Give one concrete system to design at a high level. ",
}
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
    code_language: str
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
    kinds = "\n".join(f"- type \"{t}\": {QUESTION_TYPES[t][2]}" for t in s["question_types"])
    focus = f"\nThe candidate asked to focus especially on: {s['focus']}. Include these where they fit the job.\n" if s["focus"] else ""
    llm = get_llm(0.3).with_structured_output(Topics)
    out = llm.invoke(
        [
            ("system", _style(state)),
            (
                "user",
                f"Pick exactly {n} topics for this interview, most important first, spread evenly across these kinds "
                f"of questions (set each topic's type to the key shown):\n{kinds}\n"
                "For technical topics, prefer requirements of the JOB that the resume does NOT clearly prove (for example "
                "a framework or cloud platform the job asks for), to test real gaps. For project topics, pick the "
                "candidate's work that is most relevant to this job. Coding topics are named by the small exercise, like "
                f"'{s['coding_language']}: count words in a file'; include at most {s['coding_tasks']} coding topic(s). "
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
        if not t.name.strip() or (kind == "coding" and coding >= s["coding_tasks"] and not only_coding):
            continue  # the model sometimes asks for more coding tasks than the setting allows
        coding += kind == "coding"
        picked.append((t.name.strip(), kind))
    # if the model returned too few topics, fill up with the other chosen types so the interview has the length asked for
    spare = [k for k in s["question_types"] if k != "coding"] or s["question_types"]
    i = 0
    while len(picked) < n and i < n * 2:
        picked.append((f"{QUESTION_TYPES[spare[i % len(spare)]][1]}", spare[i % len(spare)])); i += 1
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
        lang = _settings(state)["coding_language"]
        task = get_llm(0.5).with_structured_output(CodingTask).invoke(
            [
                ("system", _style(state)),
                (
                    "user",
                    f"Topic: {topic}\n\nWrite a short coding task for a live interview: the candidate writes ONE {lang} "
                    "function (or query, for SQL) of about 10 to 15 lines in a few minutes, using only the standard library. "
                    f"The language MUST be {lang}; name no other language. "
                    "Make it relevant to this job if you can (data, APIs, text, files). Say it the way an interviewer "
                    "would out loud, including one small example of input and output.\n\n"
                    f"JOB:\n{state['job_text'][:1200]}\n\nALREADY ASKED:\n{_transcript(state.get('turns', []))}",
                ),
            ]
        )
        question = task.question.strip()
        if lang != "Python":  # the model sometimes writes "Python" from the job text; the setting wins
            question = re.sub(r"\bPython\b", lang, question)
        return {
            "current_question": question, "question_kind": "main",
            "answer_format": "code", "starter_code": _starter(task.starter_code, lang), "code_language": lang,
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
                f"Topic: {topic}\nKind of question: {QUESTION_TYPES.get(kind, ('', '', 'technical'))[2]}\n\n"
                f"{TYPE_HINTS.get(kind, '')}"
                "Write the main question for this topic: exactly ONE question, one sentence, at most 30 words, "
                "the way a person would say it out loud. Make it specific to this job. If the candidate's profile "
                "shows related work, ask about that work. If it does NOT show this topic, never assume they used "
                "it: ask how they would approach it or what they know about it. Don't repeat anything already asked.\n\n"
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
            "code_language": state.get("code_language", "Python"),
        }
    )
    turn = {
        "topic": topics[state["topic_index"]],
        "kind": state["question_kind"],
        "question": state["current_question"],
        "answer": str(answer).strip(),
        "format": state.get("answer_format", "spoken"),
        "language": state.get("code_language", ""),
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


def _starter(code: str, lang: str = "Python") -> str:
    """Only a signature and a placeholder: in testing the model's starter code half-solved the task and wasn't
    valid Python (an empty loop). Built here so it is always valid and gives nothing away."""
    if lang == "Python":
        sig = next((ln.strip() for ln in code.splitlines() if ln.strip().startswith("def ") and ln.strip().endswith(":")), "")
        return f'{sig or "def solution(data):"}\n    """Write your solution here."""\n    pass\n'
    if lang == "SQL":
        return "-- Write your query here\nSELECT\n"
    m = re.search(r"(?:function|fun|func|def|static|auto|\b\w+)\s+([A-Za-z_]\w*)\s*\(", code)
    name = m.group(1) if m and m.group(1) not in {"if", "for", "while", "main"} else "solution"
    templates = {
        "JavaScript": f"function {name}(input) {{\n  // Write your solution here\n}}\n",
        "TypeScript": f"function {name}(input: any): any {{\n  // Write your solution here\n}}\n",
        "Java": f"static Object {name}(Object input) {{\n    // Write your solution here\n    return null;\n}}\n",
        "Go": f"func {name}(input interface{{}}) interface{{}} {{\n\t// Write your solution here\n\treturn nil\n}}\n",
        "Kotlin": f"fun {name}(input: Any): Any {{\n    // Write your solution here\n}}\n",
        "C++": f"auto {name}(auto input) {{\n    // Write your solution here\n}}\n",
    }
    return templates.get(lang, f"// Write your solution here\n")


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
