"""The language model the interviewer uses.

Runs locally through Ollama, so nothing leaves the machine. Change the model with the
MODEL environment variable (default qwen3:8b). `reasoning=False` turns off qwen3's long
hidden "thinking" so each step answers in about a second.
"""
import os

from langchain_ollama import ChatOllama

MODEL = os.environ.get("MODEL", "qwen3:8b")
OLLAMA_URL = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")  # another machine or a Docker service


def get_llm(temperature: float = 0.4, num_ctx: int = 8192) -> ChatOllama:
    return ChatOllama(model=MODEL, base_url=OLLAMA_URL, temperature=temperature, reasoning=False, num_ctx=num_ctx)
