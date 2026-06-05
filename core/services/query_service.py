"""Service for query and search operations"""

import re
from typing import List, Dict, Tuple, Optional
from langchain_community.vectorstores import AzureSearch
from langchain_classic.prompts import PromptTemplate

from .base_service import BaseService

CITATION_PATTERN = re.compile(r"\[(\d+)\]")
# Perplexity-style multi-cite: matches [1], [1,2], [1, 2, 3], [1-3], [1; 2], etc.
# Inner group captures the body so we can split commas/dashes/semicolons.
MULTI_CITATION_PATTERN = re.compile(r"\[([0-9][0-9,\s\-;]*)\]")


def _expand_citation_body(body: str) -> set:
    """Parse a citation body like '1,2,3', '1-3', '1; 2 ; 3' into a set of ints.

    Supports:
      - single: '1'
      - comma list: '1,2,3' or '1, 2, 3'
      - semicolon list: '1; 2; 3'
      - dash range: '1-3' -> {1,2,3}
    Invalid tokens are skipped silently.
    """
    if not body:
        return set()
    indices: set = set()
    # Split on comma/semicolon first
    parts = re.split(r"[,;]", body)
    for raw in parts:
        token = raw.strip()
        if not token:
            continue
        if "-" in token:
            try:
                a_str, b_str = token.split("-", 1)
                a, b = int(a_str.strip()), int(b_str.strip())
                if a <= b:
                    for n in range(a, b + 1):
                        indices.add(n)
                else:
                    # Treat reversed range as both endpoints, no expansion
                    indices.add(a)
                    indices.add(b)
            except ValueError:
                continue
        else:
            try:
                indices.add(int(token))
            except ValueError:
                continue
    return indices
from ..llm import LLMProvider
from ..repositories import MetadataRepository, BlobRepository
from ..retrieval import AdvancedRetriever


class QueryService(BaseService):
    """
    Handles query, search, and response generation operations.

    Responsibilities:
    - Semantic search in vector store
    - RAG response generation
    - Source attribution and URL generation
    - Agent-based query handling
    """

    def __init__(
        self,
        vector_store: AzureSearch,
        llm_provider: LLMProvider,
        metadata_repo: MetadataRepository,
        blob_repo: BlobRepository,
        advanced_retriever: Optional[AdvancedRetriever] = None,
    ):
        """
        Initialize query service with dependencies.
        """
        super().__init__("query_service")
        self.vector_store = vector_store
        self.llm_provider = llm_provider
        self.metadata_repo = metadata_repo
        self.blob_repo = blob_repo
        self.advanced_retriever = advanced_retriever
        self._orchestrator = None
        self._agent = None
        self.logger.info("QueryService initialized")

    NO_ANON_DATA_MSG = (
        "No anonymized documents found for this query. "
        "Please ensure files have been anonymized first using the Anonymization page."
    )

    def _retrieve(self, query: str, k: int = 5, anonymized_only: bool = False) -> List:
        """Retrieve documents using advanced retriever if available, else fall back to vector search."""
        if self.advanced_retriever:
            return self.advanced_retriever.retrieve(query, k=k, anonymized_only=anonymized_only)
        # No advanced retriever — in anonymized mode, return empty (no unfiltered fallback)
        if anonymized_only:
            return []
        return self.vector_store.similarity_search(query, k=k)

    @staticmethod
    def _format_numbered_context(docs: List) -> str:
        """Format retrieved docs as a numbered context block aligned with [N] citation markers.

        Each chunk is rendered as:
            [Source N] (filename, p.X)
            <chunk content>

        The N values are 1-based and match SourceItem.source_index in the response,
        so the LLM's [N] markers in the answer can be parsed back to specific sources.
        """
        blocks = []
        for idx, doc in enumerate(docs, start=1):
            meta = getattr(doc, "metadata", {}) or {}
            filename = meta.get("original_filename", "Unknown")
            page = meta.get("page")
            page_part = f", p.{page}" if page is not None else ""
            blocks.append(f"[Source {idx}] ({filename}{page_part})\n{doc.page_content}")
        return "\n\n".join(blocks)

    @staticmethod
    def _sources_to_docs(sources: List[Dict]) -> List:
        """Wrap a list of source dicts in lightweight Document-like objects so
        ``_format_numbered_context`` can render them for the claims engine.

        The agent path collects sources as plain dicts (from tool results); the
        retrieval helpers expect objects with ``page_content`` + ``metadata``.
        """
        from types import SimpleNamespace
        docs: List = []
        for s in sources:
            docs.append(
                SimpleNamespace(
                    page_content=s.get("snippet", "") or "",
                    metadata={
                        "original_filename": s.get("filename", "Unknown"),
                        "page": s.get("page"),
                        "file_hash": s.get("file_hash", ""),
                    },
                )
            )
        return docs

    # Threshold below which we don't bother running the claims-engine fallback.
    # Short conversational answers (greetings, clarifying questions) don't
    # benefit from retro-cites and the LLM call would feel like wasted latency.
    _CLAIMS_ENGINE_MIN_LEN = 80
    _CLAIMS_ENGINE_MIN_SOURCES = 2

    def _retro_cite(
        self, answer: str, docs: List, sources: List[Dict]
    ) -> Tuple[str, List[int]]:
        """Claims engine: when the primary LLM call produced an answer with no
        citation markers despite having sources available, fire a small fast-model
        call to inject [N] markers after each factual claim.

        Returns (rewritten_answer, cited_indices). Falls back to the original
        answer (with empty cited_indices) on any error so a failed retro-cite
        never breaks the user query.
        """
        if not answer or not sources:
            return answer, []
        if len(answer) < self._CLAIMS_ENGINE_MIN_LEN:
            return answer, []
        if len(sources) < self._CLAIMS_ENGINE_MIN_SOURCES:
            return answer, []

        try:
            context = self._format_numbered_context(docs)
            retro_template = """You will receive an ANSWER and a numbered list of SOURCES.
Rewrite the ANSWER by appending [N] citation markers after each factual sentence,
using the SOURCE numbers. Rules:

1. Do NOT change the meaning, ordering, or wording of the answer beyond inserting [N].
2. Every factual sentence must end with at least one [N] before its terminal punctuation.
3. Multiple supporting sources for one sentence: use [1, 3] or [1][3] — either is fine.
4. If a sentence cannot be grounded in any source, leave it without a citation
   rather than fabricating one.
5. Do not introduce new sentences. Do not summarize. Do not add commentary.
6. Output ONLY the rewritten answer text — no preamble, no explanation.

SOURCES:
{context}

ANSWER:
{answer}

REWRITTEN ANSWER (same content, citations inserted):"""

            prompt = PromptTemplate.from_template(retro_template)
            formatted = prompt.format(context=context, answer=answer)

            # Prefer the fast model to keep latency overhead low. The task is
            # mechanical (insert markers) so the smaller model is plenty.
            try:
                llm = self.llm_provider.get_llm("fast")
            except Exception:
                llm = self.llm_provider.get_llm("smart")

            self.logger.info(
                "Claims engine: retro-citing answer (len=%d, sources=%d)",
                len(answer),
                len(sources),
            )
            response = llm.invoke(formatted)
            rewritten = (response.content or "").strip()
            if not rewritten:
                return answer, []

            cited = self._extract_cited_indices(rewritten, max_index=len(sources))
            if not cited:
                # Retro-cite produced no parseable citations — keep original answer
                # rather than risk replacing it with degraded output.
                return answer, []
            return rewritten, cited
        except Exception as e:
            self.logger.warning("Claims engine failed: %s", e)
            return answer, []

    @staticmethod
    def _extract_cited_indices(answer: str, max_index: int) -> List[int]:
        """Parse all citation markers from the answer text and return the sorted
        set of cited 1-based source indices, dropping any out of range.

        Accepts every Perplexity-compatible form:
          [1]            -> {1}
          [1,2,3]        -> {1,2,3}
          [1, 2, 3]      -> {1,2,3}
          [1-3]          -> {1,2,3}
          [1; 2]         -> {1,2}
          [1][2][3]      -> {1,2,3}
        """
        if not answer or max_index <= 0:
            return []
        found: set = set()
        for body in MULTI_CITATION_PATTERN.findall(answer):
            found |= _expand_citation_body(body)
        valid = sorted(i for i in found if 1 <= i <= max_index)
        return valid

    def ask(self, query: str, anonymized_only: bool = False) -> Tuple[str, List[Dict], List[int]]:
        """
        Query the RAG system and return answer with sources and inline citation indices.

        Args:
            query: User's question
            anonymized_only: If True, search only anonymized chunks and suppress view URLs.

        Returns:
            Tuple of (answer, sources, cited_indices)
            - answer: Generated response string (may contain inline [N] markers)
            - sources: List of source dictionaries (all retrieved top-K)
            - cited_indices: 1-based source_index values the LLM cited inline
        """
        self._log_operation_start("ask", query=query[:100])

        try:
            # Retrieve relevant chunks
            self.logger.debug("Performing retrieval from vector store")
            docs = self._retrieve(query, k=5, anonymized_only=anonymized_only)
            self.logger.info(f"Retrieved {len(docs)} relevant documents")

            # In anonymized mode, if no documents found, return immediately — no LLM call
            if anonymized_only and not docs:
                return self.NO_ANON_DATA_MSG, [], []

            # Build numbered context so the LLM can emit [N] citation markers
            context = self._format_numbered_context(docs)
            self.logger.debug(f"Built context with {len(context)} characters across {len(docs)} sources")

            # Generate response with enhanced prompt
            template = """You are a senior consultant at Sikich. Your role is to provide precise, structured answers
based only on the provided context. Extract specific figures, names, dates, and obligations.
If the context does not contain the answer, state this clearly — do not speculate.

CITATION RULES (MANDATORY — non-negotiable):
1. EVERY factual sentence ends with at least one [N] citation. No exceptions.
2. Multiple sources for one claim: comma-separated [1, 3] or repeated [1][3]. Both accepted.
3. Use ONLY the source numbers shown above the chunks in the context. NEVER invent a number.
4. If you cannot ground a claim in any source, OMIT the claim. Do not write uncited
   factual statements.
5. Citations go immediately after the claim, before sentence-ending punctuation:
   "Revenue was $5M [1]." not "Revenue was $5M. [1]"
6. Do not bundle citations at the end of a paragraph or section — inline only.
7. Conversational scaffolding does not need a citation. Factual claims always do.
An uncited factual claim is a defect.

Context:
{context}

Question: {question}

Answer (be specific; cite sections/figures; use [N] markers for every factual claim):"""

            prompt = PromptTemplate.from_template(template)
            formatted_prompt = prompt.format(context=context, question=query)

            # Use the 'smart' model for high-quality answers
            llm = self.llm_provider.get_llm("smart")
            self.logger.debug("Invoking LLM for response generation")
            response = llm.invoke(formatted_prompt)
            self.logger.info(f"Generated response with {len(response.content)} characters")

            # In anonymized mode, suppress all sources/citations
            if anonymized_only:
                sources: List[Dict] = []
                cited_indices: List[int] = []
                final_answer = response.content
            else:
                sources = self._build_sources(docs, suppress_links=False)
                final_answer = response.content
                cited_indices = self._extract_cited_indices(final_answer, max_index=len(sources))
                # Claims engine: if primary LLM ignored the citation rules but we
                # do have sources, run a small retro-cite pass so the user gets
                # Perplexity-style attribution instead of a bare answer.
                if not cited_indices:
                    rewritten, retro_indices = self._retro_cite(final_answer, docs, sources)
                    if retro_indices:
                        final_answer = rewritten
                        cited_indices = retro_indices

            self._log_operation_end(
                "ask", success=True, sources_count=len(sources), cited_count=len(cited_indices)
            )

            return final_answer, sources, cited_indices
        except Exception as e:
            raise self._handle_error("ask", e, query=query[:100])

    def ask_agent(self, query: str, chat_history: List[Dict] = None, anonymized_only: bool = False) -> Tuple[str, List[Dict], List[int]]:
        """
        Query the RAG system using the agentic approach with multi-step reasoning.

        Args:
            query: User's question
            chat_history: Optional list of previous messages for context.
            anonymized_only: If True, agent tools search only anonymized chunks and suppress view URLs.

        Returns:
            Tuple of (answer, sources, cited_indices)
        """
        self._log_operation_start("ask_agent", query=query[:100])

        orch = self._get_orchestrator()
        try:
            # Import here to avoid circular dependency
            from ..agent.agent_executor import RAGAgent

            if self._agent is None:
                self.logger.info("Initializing RAG Agent...")
                smart_llm = self.llm_provider.get_llm("smart")
                self._agent = RAGAgent(smart_llm, orch)

            # Execute the agent — anonymized_only is set inside the agent's thread
            result = self._agent.invoke(
                query, chat_history=chat_history, anonymized_only=anonymized_only,
            )

            # Backward compat: agent may return (answer, sources) or (answer, sources, cited_indices)
            if isinstance(result, tuple) and len(result) == 3:
                answer, sources, cited_indices = result
            else:
                answer, sources = result
                cited_indices = self._extract_cited_indices(answer, max_index=len(sources))

            if anonymized_only:
                sources = []
                cited_indices = []
            elif not cited_indices and sources:
                # Agent answered without inline citations even though tool
                # results provided sources. Fire the claims engine to retro-fit
                # markers. We rebuild Document-like wrappers so the helper can
                # render the numbered context block.
                doc_like = self._sources_to_docs(sources)
                rewritten, retro_indices = self._retro_cite(answer, doc_like, sources)
                if retro_indices:
                    answer = rewritten
                    cited_indices = retro_indices

            self.logger.info(
                f"Agent completed. Answer length: {len(answer)}, Sources: {len(sources)}, Cited: {len(cited_indices)}"
            )
            self._log_operation_end(
                "ask_agent", success=True, sources_count=len(sources), cited_count=len(cited_indices)
            )

            return answer, sources, cited_indices

        except Exception as e:
            self.logger.warning(f"Agent query failed: {str(e)}. Falling back to simple ask()")
            return self.ask(query, anonymized_only=anonymized_only)

    # ... (get_document_view_url, _build_sources, _get_orchestrator, set_orchestrator remain the same)
    def get_document_view_url(self, file_hash: str, page: int = None, expiry_hours: int = 1) -> Optional[str]:
        """
        Get a viewable URL for a document, with optional page navigation for PDFs.

        Args:
            file_hash: SHA-256 hash of the file
            page: Optional page number for PDF navigation
            expiry_hours: Number of hours until URL expires

        Returns:
            URL string with optional #page=N fragment for PDFs
        """
        self.logger.debug(f"Generating view URL for file hash: {file_hash[:16]}...")

        try:
            # Get metadata to find blob name
            metadata = self.metadata_repo.get_by_hash(file_hash)
            if not metadata:
                self.logger.warning(f"File not found for hash: {file_hash[:16]}...")
                return None

            blob_name = metadata.get('blob_name')
            if not blob_name:
                self.logger.warning(f"No blob_name in metadata for hash: {file_hash[:16]}...")
                return None

            # Generate SAS URL
            sas_url = self.blob_repo.generate_sas_url(blob_name, expiry_hours=expiry_hours)

            if not sas_url:
                self.logger.error("Failed to generate SAS URL")
                return None

            # Add page fragment for PDFs if page is specified
            if page is not None:
                if metadata and metadata.get('file_type', '').lower() == 'pdf':
                    sas_url = f"{sas_url}#page={page}"

            self.logger.info(f"Generated view URL for {metadata.get('original_filename', 'unknown')}")

            return sas_url

        except Exception as e:
            self.logger.error(f"Failed to generate view URL: {str(e)}", exc_info=True)
            return None

    def _build_sources(self, docs: List, suppress_links: bool = False) -> List[Dict]:
        """
        Build source list from retrieved documents with view URLs.

        Args:
            docs: List of retrieved document chunks
            suppress_links: If True, omit view_url (used in anonymized mode)

        Returns:
            List of source dictionaries
        """
        sources = []
        for idx, doc in enumerate(docs, start=1):
            file_hash = doc.metadata.get('file_hash', '')
            page = doc.metadata.get('page', None)

            # Generate view URL for the source document (unless suppressed)
            view_url = None
            if file_hash and not suppress_links:
                view_url = self.get_document_view_url(file_hash, page=page)

            sources.append({
                'filename': doc.metadata.get('original_filename', 'Unknown'),
                'page': page if page is not None else 'N/A',
                'snippet': doc.page_content[:200] + '...' if len(doc.page_content) > 200 else doc.page_content,
                'file_hash': file_hash,
                'view_url': view_url,
                'source_index': idx,
            })

        self.logger.debug(f"Built {len(sources)} sources with view URLs")
        return sources

    def _get_orchestrator(self):
        """
        Get orchestrator instance for agent initialization.
        This is a temporary solution - orchestrator reference should be injected.
        """
        # This will be set by the orchestrator when initializing the service
        if hasattr(self, 'orchestrator'):
            return self.orchestrator
        raise RuntimeError("Orchestrator not set on QueryService")

    def set_orchestrator(self, orchestrator):
        """Set orchestrator reference for agent initialization"""
        self.orchestrator = orchestrator

    def ask_stream(self, query: str, anonymized_only: bool = False):
        """Stream tokens for a simple RAG query.

        Yields:
            Tuples of (token, sources, cited_indices) -- exactly one is non-None per yield.
            Final two yields carry (sources) then (cited_indices) once the answer is complete.
        """
        self._log_operation_start("ask_stream", query=query[:100])

        try:
            docs = self._retrieve(query, k=5, anonymized_only=anonymized_only)

            # In anonymized mode, if no documents found, return message — no LLM call
            if anonymized_only and not docs:
                yield (self.NO_ANON_DATA_MSG, None, None)
                yield (None, [], None)
                yield (None, None, [])
                return

            context = self._format_numbered_context(docs)

            template = """You are a senior consultant at Sikich. Your role is to provide precise, structured answers
based only on the provided context. Extract specific figures, names, dates, and obligations.
If the context does not contain the answer, state this clearly — do not speculate.

CITATION RULES (MANDATORY — non-negotiable):
1. EVERY factual sentence ends with at least one [N] citation. No exceptions.
2. Multiple sources for one claim: comma-separated [1, 3] or repeated [1][3]. Both accepted.
3. Use ONLY the source numbers shown above the chunks in the context. NEVER invent a number.
4. If you cannot ground a claim in any source, OMIT the claim. Do not write uncited
   factual statements.
5. Citations go immediately after the claim, before sentence-ending punctuation:
   "Revenue was $5M [1]." not "Revenue was $5M. [1]"
6. Do not bundle citations at the end of a paragraph or section — inline only.
7. Conversational scaffolding does not need a citation. Factual claims always do.
An uncited factual claim is a defect.

Context:
{context}

Question: {question}

Answer (be specific; cite sections/figures; use [N] markers for every factual claim):"""

            prompt = PromptTemplate.from_template(template)
            formatted_prompt = prompt.format(context=context, question=query)

            llm = self.llm_provider.get_llm("smart")

            answer_buffer: List[str] = []
            for chunk in llm.stream(formatted_prompt):
                token = chunk.content if hasattr(chunk, 'content') else str(chunk)
                if token:
                    answer_buffer.append(token)
                    yield (token, None, None)

            if anonymized_only:
                sources: List[Dict] = []
                cited_indices: List[int] = []
            else:
                sources = self._build_sources(docs, suppress_links=False)
                final_text = "".join(answer_buffer)
                cited_indices = self._extract_cited_indices(final_text, max_index=len(sources))
                # If LLM streamed an uncited answer, run the claims engine.
                # The frontend will receive an answer_patch via the agent stream
                # protocol; for the simple stream we have no patch channel, so
                # the cited_indices still arrive but the displayed text remains
                # what was streamed. Acceptable v1 — full retro-rewrite for the
                # simple non-streaming path covers the JSON endpoint already.
                if not cited_indices:
                    _, retro_indices = self._retro_cite(final_text, docs, sources)
                    if retro_indices:
                        cited_indices = retro_indices

            yield (None, sources, None)
            yield (None, None, cited_indices)

        except Exception as e:
            self.logger.error(f"Streaming ask failed: {e}", exc_info=True)
            yield (f"Error: {str(e)}", None, None)

    def ask_agent_stream(self, query: str, chat_history=None, trace_level: str = "full", anonymized_only: bool = False):
        """Stream agent query with real-time steps and LLM token streaming.

        Yields:
            Tuples of (token, sources, step, answer_patch, cited_indices) — exactly one is
            non-None per yield.  ``answer_patch`` is emitted once at the very
            end of an anonymized-mode stream and carries the fully-redacted
            final answer that should replace any streamed tokens in the UI.
            ``cited_indices`` is emitted once at the end (after sources) with the
            1-based source_index values the LLM referenced inline as [N] markers.
        """
        from ..agent.agent_executor import RAGAgent, AgentStep

        self._log_operation_start("ask_agent_stream", query=query[:100])
        self.logger.info(f"ask_agent_stream: anonymized_only={anonymized_only}")

        orch = self._get_orchestrator()

        if self._agent is None:
            self.logger.info("Initializing RAG Agent...")
            smart_llm = self.llm_provider.get_llm("smart")
            self._agent = RAGAgent(smart_llm, orch)

        try:
            answer_buffer: List[str] = []
            sources_snapshot: List[Dict] = []

            # anonymized_only is passed into the agent, which sets it in the
            # child thread where tools actually execute (thread-safe)
            for item in self._agent.invoke_with_steps(
                query, chat_history, trace_level,
                anonymized_only=anonymized_only,
            ):
                if isinstance(item, AgentStep):
                    yield (None, None, item, None, None)
                elif isinstance(item, tuple):
                    event_type, data = item
                    if event_type == "token":
                        answer_buffer.append(data or "")
                        yield (data, None, None, None, None)
                    elif event_type == "sources":
                        sources_snapshot = [] if anonymized_only else (data or [])
                        yield (None, sources_snapshot, None, None, None)
                    elif event_type == "answer_patch":
                        # Redacted final answer — replaces streamed tokens for cited_indices calc
                        answer_buffer = [data] if data else answer_buffer
                        yield (None, None, None, data, None)
                    elif event_type == "cited_indices":
                        # Agent supplied its own (registry-aware) indices
                        yield (None, None, None, None, [] if anonymized_only else (data or []))

            # If agent never emitted cited_indices, derive them from the accumulated answer text.
            final_answer = "".join(answer_buffer)
            if anonymized_only:
                cited_indices: List[int] = []
            else:
                cited_indices = self._extract_cited_indices(
                    final_answer, max_index=len(sources_snapshot)
                )
                # Claims-engine fallback for streaming agent path: if the stream
                # finished with no inline citations, run retro-cite and replace
                # the rendered answer via an answer_patch event before emitting
                # the indices.
                if not cited_indices and sources_snapshot:
                    doc_like = self._sources_to_docs(sources_snapshot)
                    rewritten, retro_indices = self._retro_cite(
                        final_answer, doc_like, sources_snapshot
                    )
                    if retro_indices:
                        yield (None, None, None, rewritten, None)
                        cited_indices = retro_indices
            yield (None, None, None, None, cited_indices)
        except Exception as e:
            self.logger.error(f"Streaming agent failed: {e}", exc_info=True)
            yield (f"Error: {str(e)}", None, None, None, None)
