"""The language model the interviewer uses.

Runs locally through Ollama, so nothing leaves the machine. Change the model with the
MODEL environment variable (default qwen3:8b). `reasoning=False` turns off qwen3's long
hidden "thinking" so each step answers in about a second.
"""
import os

from langchain_ollama import ChatOllama

MODEL = os.environ.get("MODEL", "qwen3:8b")


def get_llm(temperature: float = 0.4) -> ChatOllama:
    return ChatOllama(model=MODEL, temperature=temperature, reasoning=False, num_ctx=8192)
