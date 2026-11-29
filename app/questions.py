"""Question bank search with LlamaIndex.

The bank (data/question_bank.json) holds 67 example questions tagged by topic and level. Each one is
embedded with a local Ollama embedding model (nomic-embed-text) and stored in a LlamaIndex vector index,
saved to data/index so it is only built once. For each interview topic we retrieve the closest bank
questions at the right level and give them to the model as examples of good questions, so the questions
it writes stay realistic and at the right difficulty instead of drifting.
"""
import json
from functools import lru_cache
from pathlib import Path

from llama_index.core import Document, Settings, StorageContext, VectorStoreIndex, load_index_from_storage
from llama_index.embeddings.ollama import OllamaEmbedding

from .llm import OLLAMA_URL

DATA = Path(__file__).resolve().parents[1] / "data"
BANK = DATA / "question_bank.json"
INDEX_DIR = DATA / "index"


@lru_cache(maxsize=1)
def _index() -> VectorStoreIndex:
    Settings.embed_model = OllamaEmbedding(model_name="nomic-embed-text", base_url=OLLAMA_URL)
    Settings.llm = None  # retrieval only; the interview uses LangChain for generation
    stamp = INDEX_DIR / "bank_mtime.txt"
    bank_mtime = str(BANK.stat().st_mtime)
    if INDEX_DIR.exists() and stamp.exists() and stamp.read_text() == bank_mtime:
        return load_index_from_storage(StorageContext.from_defaults(persist_dir=str(INDEX_DIR)))
    docs = [
        Document(
            text=f"{q['topic']}: {q['question']}",
            metadata={"topic": q["topic"], "level": q["level"], "question": q["question"]},
            excluded_embed_metadata_keys=["level", "question"],
        )
        for q in json.loads(BANK.read_text())
    ]
    index = VectorStoreIndex.from_documents(docs)
    index.storage_context.persist(persist_dir=str(INDEX_DIR))
    stamp.write_text(bank_mtime)
    return index


def similar_questions(topic: str, job_hint: str, levels: list[str], k: int = 3) -> list[str]:
    """The k bank questions closest to this topic, preferring the mode's levels (in order)."""
    try:
        nodes = _index().as_retriever(similarity_top_k=12).retrieve(f"{topic}. {job_hint}")
    except Exception:
        return []  # the interview still works without examples
    # relevance first; the mode's preferred level is only a small bonus (sorting by level first put
    # off-topic "hard" questions above the on-topic one in testing)
    rank = {lvl: i for i, lvl in enumerate(levels)}
    picked = [n for n in nodes if n.metadata.get("level") in rank]
    picked.sort(key=lambda n: -((n.score or 0) - 0.02 * rank[n.metadata["level"]]))
    return [n.metadata["question"] for n in picked[:k]]


def warm_up() -> None:
    _index()
