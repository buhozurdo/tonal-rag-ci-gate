"""The RAG pipeline under test: ai-rag-common-framework, offline and deterministic.

Retrieval is the framework's BM25 index. Generation is extractive: it quotes the
sentences that best cover the question, or says it does not know.
"""

import re
import xml.sax.saxutils
from collections.abc import Sequence
from dataclasses import dataclass

from common_framework import Document, RAGEngine, RecursiveTextSplitter
from common_framework.core._async import run_sync
from common_framework.core.llm import BaseLLMClient, ChatResponse
from common_framework.rag.bm25 import BM25Index
from common_framework.rag.models import SearchResult
from common_framework.rag.strategies import BaseRetrievalStrategy

from rag_gate.text import content_terms

NO_ANSWER = "I cannot find the answer in the provided documents."
TOP_K = 4
MAX_SENTENCES = 2
MIN_COVERAGE = 0.5

_DOCUMENT = re.compile(r'<document id="[^"]*">\n(.*?)\n</document>', re.DOTALL)
# The engine escapes documents, so the first </context> is the real end of the evidence.
_PROMPT = re.compile(r"(.*?)\n</context>\n\nUser Question: (.*)\n\nAnswer:$", re.DOTALL)


@dataclass(frozen=True)
class Answer:
    answer: str
    doc_ids: list[str]
    contexts: list[str]


class Bm25Strategy(BaseRetrievalStrategy):
    """BM25 with a total order.

    The framework's own search leaves equal scores in set order, which changes with
    Python's hash seed. Ranking every chunk and breaking ties by id removes that.
    """

    def __init__(self, chunks: Sequence[Document]) -> None:
        self._size = len(chunks)
        self._index = BM25Index()
        self._index.add_documents(list(chunks))

    async def retrieve(self, query, engine, top_k=TOP_K, **_) -> list[SearchResult]:
        results = self._index.search(query, top_k=self._size)
        results.sort(
            key=lambda r: (-r.score, r.document.metadata["parent_id"], r.document.metadata["chunk_index"])
        )
        return results[:top_k]


def _sentences(text: str) -> list[str]:
    """Split prose into sentences, keeping list items and table rows whole. Headings are not answers."""
    parts: list[str] = []
    text = re.sub(r"(?m)^(#{1,6} .*)$", r"\1\n", text)
    for line in re.sub(r"(?<![\n|])\n(?![\n|*\-#]|```)", " ", text).splitlines():
        line = line.strip()
        if line.startswith("#"):
            continue
        if line.startswith(("|", "-", "*")):
            parts.append(line)
        else:
            parts.extend(re.split(r"(?<=[.!?])\s+(?=[A-Z`*])", line))
    return [part for part in parts if content_terms(part)]


class ExtractiveClient(BaseLLMClient):
    """Stands in for an LLM: quotes the context instead of writing new text."""

    async def complete(self, messages, model=None, temperature=None, **_) -> ChatResponse:
        prompt = messages[-1].text_content()
        evidence, question = _PROMPT.match(prompt).groups()
        contexts = [xml.sax.saxutils.unescape(c) for c in _DOCUMENT.findall(evidence)]
        return ChatResponse(content=self._answer(content_terms(question), contexts), model="extractive-v1")

    async def structured_complete(self, messages, response_model, model=None, **_):
        raise NotImplementedError("the extractive client only quotes text")

    @staticmethod
    def _answer(question: set[str], contexts: Sequence[str]) -> str:
        candidates = [(s, content_terms(s)) for context in contexts for s in _sentences(context)]
        chosen: list[str] = []
        missing = set(question)
        while candidates and missing and len(chosen) < MAX_SENTENCES:
            sentence, terms = max(candidates, key=lambda c: len(c[1] & missing))
            if not terms & missing:
                break
            chosen.append(sentence)
            missing -= terms
        if not question or 1 - len(missing) / len(question) < MIN_COVERAGE:
            return NO_ANSWER
        return "\n".join(chosen)


class Pipeline:
    """Indexes documents once and answers questions about them."""

    def __init__(self, documents: Sequence[Document]) -> None:
        chunks = RecursiveTextSplitter(chunk_size=1200, chunk_overlap=0).split_documents(list(documents))
        self._engine = RAGEngine(
            llm_client=ExtractiveClient(), retrieval_strategy=Bm25Strategy(chunks)
        )

    def ask(self, question: str) -> Answer:
        response = run_sync(self._engine.query(question, top_k=TOP_K))
        return Answer(
            answer=response.answer,
            doc_ids=list(dict.fromkeys(s.document.metadata["parent_id"] for s in response.sources)),
            contexts=[s.document.content for s in response.sources],
        )
