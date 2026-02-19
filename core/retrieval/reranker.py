"""Re-ranker implementations: LLMReranker (default) and CohereReranker (optional)."""

import json
from abc import ABC, abstractmethod
from typing import List

from langchain_core.documents import Document
from langchain_openai import AzureChatOpenAI

from ..utils.logger import setup_logger


class Reranker(ABC):
    @abstractmethod
    def rerank(self, query: str, documents: List[Document], top_k: int) -> List[Document]:
        ...


class CohereReranker(Reranker):
    """Calls Cohere Rerank API. `import cohere` is inside __init__ so a missing
    package does not crash the module at import time."""

    def __init__(self, api_key: str, model: str = "rerank-english-v3.0"):
        import cohere  # noqa: PLC0415 — deferred import for optional dependency

        self.client = cohere.Client(api_key)
        self.model = model
        self.logger = setup_logger("cohere_reranker")

    def rerank(self, query: str, documents: List[Document], top_k: int) -> List[Document]:
        try:
            texts = [d.page_content for d in documents]
            response = self.client.rerank(
                model=self.model, query=query, documents=texts, top_n=top_k
            )
            return [documents[r.index] for r in response.results]
        except Exception as e:
            self.logger.warning(f"Cohere rerank failed, returning top-{top_k} as-is: {e}")
            return documents[:top_k]


class LLMReranker(Reranker):
    """
    Single LLM call to re-rank candidates. No external API needed.
    Sends all N docs as numbered excerpts + query; prompts for a JSON index array.
    Falls back to docs[:top_k] on parse failure.
    """

    RERANK_PROMPT = """You are a relevance judge for a document retrieval system.
Given a query and numbered document excerpts, return a JSON array of the indices of the top {top_k}
most relevant documents, ordered from most to least relevant.

Query: {query}

Documents:
{documents_text}

Return ONLY a JSON array of integers, e.g. [2, 0, 4, 1, 3]. No explanation."""

    def __init__(self, llm: AzureChatOpenAI):
        self.llm = llm
        self.logger = setup_logger("llm_reranker")

    def rerank(self, query: str, documents: List[Document], top_k: int) -> List[Document]:
        try:
            docs_text = "\n".join(
                f"{i}: {d.page_content[:300]}" for i, d in enumerate(documents)
            )
            prompt = self.RERANK_PROMPT.format(
                top_k=top_k, query=query, documents_text=docs_text
            )
            response = self.llm.invoke(prompt)
            raw = response.content.strip()
            start, end = raw.find("["), raw.rfind("]") + 1
            indices = json.loads(raw[start:end])
            return [
                documents[i]
                for i in indices
                if isinstance(i, int) and i < len(documents)
            ][:top_k]
        except Exception as e:
            self.logger.warning(f"LLM rerank failed, returning top-{top_k} as-is: {e}")
            return documents[:top_k]
