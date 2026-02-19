"""LLM-based query rewriting for multi-query retrieval."""

import json
import re
from typing import List

from langchain_openai import AzureChatOpenAI

from ..utils.logger import setup_logger


class QueryRewriter:
    """
    Rewrites a user query into multiple targeted search queries.
    Uses the "fast" (cheap) LLM. Returns [original] + variants.
    Falls back to [original] on any failure.
    """

    REWRITE_PROMPT = """You are a search query optimizer for an enterprise document retrieval system.
Given a user question, generate {n} alternative search queries targeting different aspects/phrasings.
Return ONLY a JSON array of strings, no explanation.

Original question: {query}

Example output: ["query variant 1", "query variant 2", "query variant 3"]"""

    def __init__(self, llm: AzureChatOpenAI, n_variants: int = 3):
        self.llm = llm
        self.n_variants = n_variants
        self.logger = setup_logger("query_rewriter")

    def rewrite(self, query: str) -> List[str]:
        """Return [original_query] + up to n_variants LLM-generated alternatives."""
        try:
            prompt = self.REWRITE_PROMPT.format(n=self.n_variants, query=query)
            response = self.llm.invoke(prompt)
            variants = self._parse_variants(response.content)
            return [query] + variants[: self.n_variants]
        except Exception as e:
            self.logger.warning(f"Query rewriting failed, using original: {e}")
            return [query]

    def _parse_variants(self, raw: str) -> List[str]:
        """Parse JSON array from LLM response; regex fallback."""
        try:
            return json.loads(raw)
        except Exception:
            match = re.search(r"\[.*\]", raw, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group())
                except Exception:
                    pass
        return []
