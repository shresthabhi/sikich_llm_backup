"""Service for query and search operations"""

from typing import List, Dict, Tuple, Optional
from langchain_community.vectorstores import AzureSearch
from langchain_classic.prompts import PromptTemplate

from .base_service import BaseService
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

    def ask(self, query: str, anonymized_only: bool = False) -> Tuple[str, List[Dict]]:
        """
        Query the RAG system and return answer with sources.

        Args:
            query: User's question
            anonymized_only: If True, search only anonymized chunks and suppress view URLs.

        Returns:
            Tuple of (answer, sources)
            - answer: Generated response string
            - sources: List of source dictionaries with metadata
        """
        self._log_operation_start("ask", query=query[:100])

        try:
            # Retrieve relevant chunks
            self.logger.debug("Performing retrieval from vector store")
            docs = self._retrieve(query, k=5, anonymized_only=anonymized_only)
            self.logger.info(f"Retrieved {len(docs)} relevant documents")

            # In anonymized mode, if no documents found, return immediately — no LLM call
            if anonymized_only and not docs:
                return self.NO_ANON_DATA_MSG, []

            # Build context
            context = "\n\n".join([doc.page_content for doc in docs])
            self.logger.debug(f"Built context with {len(context)} characters")

            # Generate response with enhanced prompt
            template = """You are a senior consultant at Sikich. Your role is to provide precise, structured answers
based only on the provided context. Extract specific figures, names, dates, and obligations.
If the context does not contain the answer, state this clearly — do not speculate.

Context:
{context}

Question: {question}

Answer (be specific, cite sections or figures when present):"""

            prompt = PromptTemplate.from_template(template)
            formatted_prompt = prompt.format(context=context, question=query)
            
            # Use the 'smart' model for high-quality answers
            llm = self.llm_provider.get_llm("smart")
            self.logger.debug("Invoking LLM for response generation")
            response = llm.invoke(formatted_prompt)
            self.logger.info(f"Generated response with {len(response.content)} characters")

            # In anonymized mode, suppress all sources/citations
            sources = [] if anonymized_only else self._build_sources(docs, suppress_links=False)

            self._log_operation_end("ask", success=True, sources_count=len(sources))

            return response.content, sources
        except Exception as e:
            raise self._handle_error("ask", e, query=query[:100])

    def ask_agent(self, query: str, chat_history: List[Dict] = None, anonymized_only: bool = False) -> Tuple[str, List[Dict]]:
        """
        Query the RAG system using the agentic approach with multi-step reasoning.

        This method uses the RAG Agent which can:
        - Search documents with semantic similarity
        - List available files and filter by tags
        - Compare information across multiple documents
        - Summarize specific documents
        - Perform multi-step reasoning for complex queries

        Args:
            query: User's question
            chat_history: Optional list of previous messages for context
                         [{"role": "user"|"assistant", "content": "..."}]
            anonymized_only: If True, agent tools search only anonymized chunks and suppress view URLs.

        Returns:
            Tuple of (answer, sources)
            - answer: Generated response string
            - sources: List of source dictionaries with metadata and view URLs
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
            answer, sources = self._agent.invoke(
                query, chat_history=chat_history, anonymized_only=anonymized_only,
            )

            self.logger.info(f"Agent completed. Answer length: {len(answer)}, Sources: {len(sources)}")
            self._log_operation_end("ask_agent", success=True, sources_count=len(sources))

            return answer, sources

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
        for doc in docs:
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
                'view_url': view_url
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
            Tuples of (token, sources) -- one is always None per yield.
            Final yield has sources.
        """
        self._log_operation_start("ask_stream", query=query[:100])

        try:
            docs = self._retrieve(query, k=5, anonymized_only=anonymized_only)

            # In anonymized mode, if no documents found, return message — no LLM call
            if anonymized_only and not docs:
                yield (self.NO_ANON_DATA_MSG, None)
                yield (None, [])
                return

            context = "\n\n".join([doc.page_content for doc in docs])

            template = """You are a senior consultant at Sikich. Your role is to provide precise, structured answers
based only on the provided context. Extract specific figures, names, dates, and obligations.
If the context does not contain the answer, state this clearly — do not speculate.

Context:
{context}

Question: {question}

Answer (be specific, cite sections or figures when present):"""

            prompt = PromptTemplate.from_template(template)
            formatted_prompt = prompt.format(context=context, question=query)

            llm = self.llm_provider.get_llm("smart")

            for chunk in llm.stream(formatted_prompt):
                token = chunk.content if hasattr(chunk, 'content') else str(chunk)
                if token:
                    yield (token, None)

            sources = [] if anonymized_only else self._build_sources(docs, suppress_links=False)
            yield (None, sources)

        except Exception as e:
            self.logger.error(f"Streaming ask failed: {e}", exc_info=True)
            yield (f"Error: {str(e)}", None)

    def ask_agent_stream(self, query: str, chat_history=None, trace_level: str = "full", anonymized_only: bool = False):
        """Stream agent query with real-time steps and LLM token streaming.

        Yields:
            Tuples of (token, sources, step, answer_patch) — exactly one is
            non-None per yield.  ``answer_patch`` is emitted once at the very
            end of an anonymized-mode stream and carries the fully-redacted
            final answer that should replace any streamed tokens in the UI.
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
            # anonymized_only is passed into the agent, which sets it in the
            # child thread where tools actually execute (thread-safe)
            for item in self._agent.invoke_with_steps(
                query, chat_history, trace_level,
                anonymized_only=anonymized_only,
            ):
                if isinstance(item, AgentStep):
                    yield (None, None, item, None)
                elif isinstance(item, tuple):
                    event_type, data = item
                    if event_type == "token":
                        yield (data, None, None, None)
                    elif event_type == "sources":
                        # Suppress source view URLs in anonymized mode
                        yield (None, [] if anonymized_only else data, None, None)
                    elif event_type == "answer_patch":
                        # Redacted final answer — forward to caller
                        yield (None, None, None, data)
        except Exception as e:
            self.logger.error(f"Streaming agent failed: {e}", exc_info=True)
            yield (f"Error: {str(e)}", None, None, None)
