"""Advanced retrieval pipeline: query rewriting → hybrid search → dedup → re-ranking."""

from typing import List, Optional

from langchain_core.documents import Document
from langchain_community.vectorstores import AzureSearch

from .query_rewriter import QueryRewriter
from .reranker import Reranker
from ..utils.logger import setup_logger


class AdvancedRetriever:
    """
    Orchestrates: query rewriting → hybrid search → deduplication → re-ranking.

    Drop-in replacement for vector_store.similarity_search() calls.
    All stages are opt-in; the pipeline degrades gracefully when disabled.
    """

    def __init__(
        self,
        vector_store: AzureSearch,
        query_rewriter: Optional[QueryRewriter] = None,
        reranker: Optional[Reranker] = None,
        candidate_count: int = 50,
        top_k: int = 5,
        hybrid_search_enabled: bool = True,
        query_rewriting_enabled: bool = False,
        reranking_enabled: bool = False,
    ):
        self.vector_store = vector_store
        self.query_rewriter = query_rewriter
        self.reranker = reranker
        self.candidate_count = candidate_count
        self.top_k = top_k
        self.hybrid_search_enabled = hybrid_search_enabled
        self.query_rewriting_enabled = query_rewriting_enabled
        self.reranking_enabled = reranking_enabled
        self.logger = setup_logger("advanced_retriever")

    def retrieve(
        self,
        query: str,
        k: Optional[int] = None,
        file_filter: Optional[str] = None,
        anonymized_only: bool = False,
        doc_category: Optional[str] = None,
    ) -> List[Document]:
        """
        Full retrieval pipeline. Returns up to k documents.

        Args:
            query: User query string.
            k: Override for self.top_k.
            file_filter: Optional filename substring filter applied post-retrieval.
            anonymized_only: If True, return only anonymized chunks; else only original.
            doc_category: Optional document category filter (e.g., "SOW", "MSA", "Meeting Notes").
        """
        effective_k = k if k is not None else self.top_k
        fetch_count = self.candidate_count if self.reranking_enabled else effective_k

        # Build OData filter combining is_anonymized and doc_category
        filter_parts = []
        filter_parts.append("is_anonymized eq 'true'" if anonymized_only else "is_anonymized eq 'false'")
        if doc_category:
            # Include unclassified docs (empty/null) so we don't miss un-patched chunks
            filter_parts.append(
                f"(document_category eq '{doc_category}' or document_category eq '' or document_category eq null)"
            )
        combined_filter = " and ".join(filter_parts)

        queries = self._get_queries(query)

        all_docs: List[Document] = []
        for q in queries:
            all_docs.extend(self._search_single(q, fetch_count, filters=combined_filter))

        deduped = self._deduplicate(all_docs)

        if file_filter:
            deduped = self._apply_file_filter(deduped, file_filter)

        if self.reranking_enabled and self.reranker and len(deduped) > effective_k:
            return self.reranker.rerank(query, deduped, top_k=effective_k)

        return deduped[:effective_k]

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _get_queries(self, query: str) -> List[str]:
        if self.query_rewriting_enabled and self.query_rewriter:
            return self.query_rewriter.rewrite(query)
        return [query]

    def _search_single(self, query: str, candidate_count: int, filters: Optional[str] = None) -> List[Document]:
        kwargs: dict = {"k": candidate_count}
        if filters:
            kwargs["filters"] = filters
        if self.hybrid_search_enabled:
            try:
                return self.vector_store.similarity_search(
                    query, search_type="hybrid", **kwargs
                )
            except Exception as e:
                self.logger.warning(f"Hybrid search failed, falling back to vector: {e}")
        return self.vector_store.similarity_search(query, **kwargs)

    def _deduplicate(self, docs: List[Document]) -> List[Document]:
        seen, result = set(), []
        for d in docs:
            key = (d.metadata.get("file_hash", ""), d.page_content[:100])
            if key not in seen:
                seen.add(key)
                result.append(d)
        return result

    def _apply_file_filter(self, docs: List[Document], file_filter: str) -> List[Document]:
        return [
            d
            for d in docs
            if file_filter.lower() in d.metadata.get("original_filename", "").lower()
        ]
