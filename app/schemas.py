"""Shapes the model must answer in (structured output).

LangChain turns each class into a JSON schema and makes the model fill it, so the code gets clean
Python objects instead of free text it has to parse. Field order matters: a decision comes before
its explanation, so the model decides first and explains what it decided.
"""
from typing import Literal

from pydantic import BaseModel, Field

# ---------- understanding the resume and the job ----------


class Experience(BaseModel):
    role: str
    company: str
    period: str = Field(description="As written, e.g. 'Jan 2026 - Present'; empty if missing")
    highlights: list[str] = Field(description="The concrete achievements listed, kept close to the original wording")


class Project(BaseModel):
    name: str
    description: str = Field(description="One sentence")
    highlights: list[str] = Field(description="Results, numbers and technologies mentioned")


class Profile(BaseModel):
    name: str = Field(description="Candidate's full name; empty if not found")
    headline: str = Field(description="Their title or one-line summary, e.g. 'Software Engineer, AI/ML'")
    summary: str = Field(description="Two sentences describing the candidate, using only facts in the resume")
    skills: list[str] = Field(description="Technical skills, tools and languages, as listed")
    experience: list[Experience]
    projects: list[Project]
    education: list[str] = Field(description="One line per degree or certification")


class JobSpec(BaseModel):
    title: str
    company: str = Field(description="Company name; empty if not stated")
    level: Literal["intern", "junior", "mid", "senior", "lead", "unspecified"]
    summary: str = Field(description="Two sentences: what this person will do")
    must_have: list[str] = Field(description="Required skills and experience, short phrases")
    nice_to_have: list[str] = Field(description="Preferred or bonus skills, short phrases")
    responsibilities: list[str] = Field(description="Main duties, short phrases")
    interview_focus: list[str] = Field(
        description="4 to 6 areas a good interviewer for this role would probe, short phrases"
    )


# ---------- running the interview ----------


class Topic(BaseModel):
    name: str = Field(description="Short topic name, 2 to 6 words")
    type: str = Field(description="One of the allowed question type keys")


class Topics(BaseModel):
    topics: list[Topic] = Field(description="Interview topics, most important first")


class CodingTask(BaseModel):
    question: str = Field(
        description="The task as the interviewer would say it, 1 to 3 sentences: what the function must do, "
        "with one small example of input and output"
    )
    starter_code: str = Field(description="Only the Python function signature with a docstring and 'pass', 3 to 5 lines")


class Question(BaseModel):
    question: str = Field(description="Exactly one question, one sentence, at most 30 words")


class Decision(BaseModel):
    # follow_up_question has no default on purpose: with a default the model often chose "follow_up"
    # and left the question empty (found in the first end-to-end run).
    action: Literal["follow_up", "next_topic"]
    reason: str = Field(description="One short sentence: why")
    acknowledgement: str = Field(
        description="What the interviewer says out loud before the next question: one short, natural, neutral "
        "sentence like 'Thanks, that's clear.' or 'Okay, I see.' At most 10 words. Don't score, judge or praise "
        "the answer, and don't ask a question here."
    )
    follow_up_question: str = Field(
        description="If follow_up: exactly one question (one sentence, at most 30 words) about something "
        "the candidate said. If next_topic: an empty string."
    )


# ---------- scoring ----------


class AnswerScore(BaseModel):
    relevance: int = Field(ge=1, le=5, description="Did it answer the question that was asked?")
    depth: int = Field(ge=1, le=5, description="Explains how and why, trade-offs, not just what")
    specificity: int = Field(ge=1, le=5, description="Concrete examples, numbers, named tools or decisions")
    clarity: int = Field(ge=1, le=5, description="Well structured and easy to follow")
    strengths: str = Field(description="One sentence: what was good. If nothing, say so plainly.")
    improve: str = Field(description="One or two sentences: the most useful thing to add or fix")
    better_answer: str = Field(
        description="A stronger version of THEIR answer in 2 to 4 sentences, first person. Use only facts from "
        "their answer or their profile, plus general technical knowledge. Any experience, project or number "
        "they did not mention must be a placeholder in square brackets, e.g. '[a project where you cleaned "
        "customer data]'. Never state invented experience as fact."
    )


class Report(BaseModel):
    summary: str = Field(description="Two or three sentences on how the interview went overall")
    strengths: list[str] = Field(description="2 to 4 short points")
    focus_areas: list[str] = Field(description="2 to 4 short points: what to work on")
    next_steps: list[str] = Field(description="2 to 4 concrete practice actions for the next week")


class Hint(BaseModel):
    hint: str = Field(description="One short nudge (at most 25 words) that helps the candidate start, without giving the answer")


class Tip(BaseModel):
    tip: str = Field(description="One short coaching tip (at most 25 words) about the candidate's last answer: what to add or do differently")
