"""Shapes the model must answer in (structured output).

LangChain turns each class into a JSON schema and makes the model fill it, so the code
gets clean Python objects instead of free text it has to parse.
"""
from typing import Literal

from pydantic import BaseModel, Field


class Topics(BaseModel):
    topics: list[str] = Field(
        description="3 to 4 short interview topics (2 to 6 words each), most important first"
    )


class Question(BaseModel):
    question: str = Field(description="Exactly one question, one sentence, at most 30 words")


class Decision(BaseModel):
    # decision first, then the reason and the follow-up, so the model decides before it explains.
    # follow_up_question has no default on purpose: with a default the model often chose "follow_up"
    # and left the question empty (found in the first end-to-end run).
    action: Literal["follow_up", "next_topic"]
    reason: str = Field(description="One short sentence: why")
    follow_up_question: str = Field(
        description="If follow_up: exactly one question (one sentence, at most 30 words) about something "
        "the candidate said. If next_topic: an empty string."
    )
