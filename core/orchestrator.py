"""
Enhanced Azure RAG Orchestrator (Refactored)
"""

from typing import Any, List, Dict, Tuple, Optional
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import SearchField, SearchFieldDataType
from azure.core.credentials import AzureKeyCredential
from azure.storage.blob import BlobServiceClient
from azure.data.tables import TableServiceClient
from langchain_community.vectorstores import AzureSearch
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Configuration and repositories
from .config import Settings
from .llm import LLMProvider
from .repositories import (
    AzureTableMetadataRepository,
    AzureBlobRepository,
    GraphRepository,
)
# Services
from .services import (
    IngestService,
    QueryService,
    FileService,
    DocumentService,
    ReprocessingService
)
# Retrieval
from .retrieval import AdvancedRetriever, QueryRewriter, CohereReranker, LLMReranker
# Utilities
from .repositories.metadata_manager import FileMetadataManager
from .processing.file_processor import MultiFormatProcessor
from .processing.deduplication import DeduplicationService
from .processing.chunker import SmartChunker
from .processing.anonymizer_v2 import AnonymizationServiceV2
from .processing.entity_detector import EntityDetectionPipeline
from .services.name_list_service import NameListService
from .utils.logger import setup_logger


class EnhancedAzureRAGOrchestrator:
    """
    Main orchestrator for RAG operations.
    """

    def __init__(self):
        """Initialize all Azure services, repositories, and business services"""
        self.logger = setup_logger("orchestrator")
        self.logger.info("Initializing EnhancedAzureRAGOrchestrator")

        self.settings = Settings()
        self.logger.info("Configuration loaded and validated")

        # Initialize the centralized LLM provider
        self.llm_provider = LLMProvider(self.settings)
        self.logger.info("LLM Provider initialized with smart, fast, and embedding models.")

        # Initialize Azure AI Search (Vector Store)
        self.vector_store = AzureSearch(
            azure_search_endpoint=self.settings.azure_search_endpoint,
            azure_search_key=self.settings.azure_search_key,
            index_name=self.settings.azure_search_index_name,
            embedding_function=self.llm_provider.get_embedding_model().embed_query,
        )

        # Initialize smart chunker (MarkdownHeader + RecursiveCharacter fallback)
        self.text_splitter = SmartChunker(
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
        )

        # Raw Azure AI Search client — used by IngestService for chunk deletion by file_hash
        self.search_client = SearchClient(
            endpoint=self.settings.azure_search_endpoint,
            index_name=self.settings.azure_search_index_name,
            credential=AzureKeyCredential(self.settings.azure_search_key),
        )

        # Ensure filterable fields exist in the search index
        self._ensure_anonymization_index_field()
        self._ensure_document_category_index_field()

        # Initialize blob storage client
        self.blob_service = BlobServiceClient.from_connection_string(
            self.settings.azure_storage_connection_string
        )
        self.container_name = self.settings.azure_storage_container

        # Initialize legacy managers and utilities
        self.metadata_manager = FileMetadataManager(
            connection_string=self.settings.azure_storage_connection_string,
            table_name=self.settings.azure_metadata_table_name
        )
        # Initialize Document Intelligence loader (optional — for table-aware PDF extraction)
        doc_intelligence_loader = None
        if self.settings.doc_intelligence_enabled:
            from .processing.doc_intelligence import DocIntelligenceLoader
            doc_intelligence_loader = DocIntelligenceLoader(
                endpoint=self.settings.azure_doc_intelligence_endpoint,
                key=self.settings.azure_doc_intelligence_key,
            )
            self.logger.info("Azure Document Intelligence loader initialized")

        self.file_processor = MultiFormatProcessor(
            doc_intelligence_loader=doc_intelligence_loader,
        )
        self.dedup_service = DeduplicationService(self.metadata_manager)

        # Initialize anonymization v2 (human-in-the-loop with entity detection pipeline)
        self.anonymizer_v2 = None
        self.name_list_service = None
        self.entity_pipeline = None

        # Initialize repositories
        self.metadata_repo = AzureTableMetadataRepository(
            connection_string=self.settings.azure_storage_connection_string,
            table_name=self.settings.azure_metadata_table_name
        )
        self.blob_repo = AzureBlobRepository(
            blob_service_client=self.blob_service,
            container_name=self.container_name
        )

        # Initialize advanced retriever
        self.advanced_retriever = self._build_advanced_retriever()

        # Initialize optional Graph repository (Cosmos DB Gremlin)
        self.graph_repo = None
        self.anon_graph_repo = None
        if self.settings.graph_enabled:
            try:
                self.graph_repo = GraphRepository(
                    endpoint=self.settings.cosmos_gremlin_endpoint,
                    key=self.settings.cosmos_gremlin_key,
                    database=self.settings.cosmos_gremlin_database,
                    graph=self.settings.cosmos_gremlin_graph,
                )
                self.logger.info("Graph repository (Cosmos DB Gremlin) initialized")
            except Exception as e:
                self.logger.warning(f"Failed to initialize graph repository: {e}")
                self.graph_repo = None

            # Anonymized graph — separate collection for anonymized data
            try:
                self.anon_graph_repo = GraphRepository(
                    endpoint=self.settings.cosmos_gremlin_endpoint,
                    key=self.settings.cosmos_gremlin_key,
                    database=self.settings.cosmos_gremlin_database,
                    graph=self.settings.cosmos_gremlin_anon_graph,
                )
                self.logger.info("Anonymized graph repository initialized")
            except Exception as e:
                self.logger.warning(f"Failed to initialize anonymized graph: {e}")
                self.anon_graph_repo = None

        # Initialize services with dependency injection
        self.ingest_service = IngestService(
            metadata_repo=self.metadata_repo,
            blob_repo=self.blob_repo,
            vector_store=self.vector_store,
            text_splitter=self.text_splitter,
            file_processor=self.file_processor,
            dedup_service=self.dedup_service,
            llm_provider=self.llm_provider,
            graph_repo=self.graph_repo,
            search_client=self.search_client,
        )
        self.ingest_service._settings = self.settings

        self.query_service = QueryService(
            vector_store=self.vector_store,
            llm_provider=self.llm_provider,
            metadata_repo=self.metadata_repo,
            blob_repo=self.blob_repo,
            advanced_retriever=self.advanced_retriever,
        )
        self.query_service.set_orchestrator(self)

        self.file_service = FileService(
            metadata_repo=self.metadata_repo,
            blob_repo=self.blob_repo,
            vector_store=self.vector_store,
            graph_repo=self.graph_repo,
            search_client=self.search_client,
        )
        
        self.reprocessing_service = ReprocessingService(
            metadata_repo=self.metadata_repo,
            ingest_service=self.ingest_service
        )

        try:
            from .document_generation.template_manager import TemplateManager
            from .document_generation.document_generator import DocumentGenerator

            self.template_manager = TemplateManager(templates_dir=self.settings.templates_dir)
            self.document_generator = DocumentGenerator(
                blob_service_client=self.blob_service,
                template_manager=self.template_manager
            )
            self.document_service = DocumentService(
                metadata_repo=self.metadata_repo,
                template_manager=self.template_manager,
                document_generator=self.document_generator
            )
            self.logger.info("Document generation system initialized")
        except Exception as e:
            self.logger.error(f"Failed to initialize document generation: {e}")
            self.template_manager = None
            self.document_generator = None
            self.document_service = DocumentService(
                metadata_repo=self.metadata_repo,
                template_manager=None,
                document_generator=None
            )

        # Initialize Template Service (upload / analyse / chat-fill / generate)
        self.template_service = None
        try:
            from .document_generation.template_analyzer import TemplateAnalyzer
            from .repositories.template_repository import TemplateRepository
            from .services.template_service import TemplateService

            template_repo = TemplateRepository(
                connection_string=self.settings.azure_storage_connection_string,
                table_name=self.settings.docgen_templates_table,
            )
            template_analyzer = TemplateAnalyzer(
                llm=self.llm_provider.get_llm("smart"),
            )
            self.template_service = TemplateService(
                template_repo=template_repo,
                analyzer=template_analyzer,
                blob_repo=self.blob_repo,
                llm=self.llm_provider.get_llm("smart"),
                fast_llm=self.llm_provider.get_llm("fast"),
            )
            self.logger.info("Template Service initialized")
        except Exception as e:
            self.logger.warning(f"Failed to initialize Template Service: {e}")

        # Initialize Anonymization V2 (human-in-the-loop entity detection + redaction)
        try:
            entity_pipeline = EntityDetectionPipeline(spacy_model=self.settings.spacy_model)
            self.entity_pipeline = entity_pipeline  # expose for runtime chat-redaction
            anon_v2 = AnonymizationServiceV2(pipeline=entity_pipeline)
            anon_table_svc = TableServiceClient.from_connection_string(
                self.settings.azure_storage_connection_string,
            )
            self.name_list_service = NameListService(
                table_service_client=anon_table_svc,
                redact_table_name=self.settings.redact_names_table,
                dnr_table_name=self.settings.dnr_names_table,
                anonymizer=anon_v2,
                blob_repo=self.blob_repo,
                metadata_repo=self.metadata_repo,
                file_processor=self.file_processor,
                llm_provider=self.llm_provider,
            )
            self.anonymizer_v2 = anon_v2
            self.name_list_service.set_mapping_table_name(self.settings.anonymization_mapping_table)
            self.name_list_service.llm_extraction_enabled = self.settings.llm_extraction_enabled
            self.logger.info("Anonymization V2 (EntityDetectionPipeline) + NameListService initialized")
        except Exception as e:
            self.logger.warning(f"Failed to initialize Anonymization V2: {e}")

        # Initialize Job History Service (persistent background job tracking)
        self.job_history_service = None
        try:
            from .services.job_history_service import JobHistoryService
            job_table_svc = TableServiceClient.from_connection_string(
                self.settings.azure_storage_connection_string,
            )
            self.job_history_service = JobHistoryService(
                table_service_client=job_table_svc,
                table_name=self.settings.job_history_table,
            )
            self.logger.info("JobHistoryService initialized")
        except Exception as e:
            self.logger.warning(f"Failed to initialize JobHistoryService: {e}")

        # Initialize Presentation Service (optional — requires presentation modules)
        self.presentation_service = None
        try:
            from .repositories.presentation_repository import PresentationRepository
            from .services.presentation_service import PresentationService
            pres_repo = PresentationRepository(
                connection_string=self.settings.azure_storage_connection_string,
                table_name=self.settings.presentations_table,
                container_name=self.settings.presentations_container,
            )
            self.presentation_service = PresentationService(
                llm_provider=self.llm_provider,
                repository=pres_repo,
            )
            self.logger.info("PresentationService initialized")
        except Exception as e:
            self.logger.warning(f"PresentationService not available: {e}")

        self.logger.info("EnhancedAzureRAGOrchestrator initialization complete")

    # =========================================================================
    # PRIVATE HELPERS
    # =========================================================================

    def _ensure_anonymization_index_field(self) -> None:
        """Add 'is_anonymized' filterable field to the Azure AI Search index if missing."""
        try:
            index_client = SearchIndexClient(
                endpoint=self.settings.azure_search_endpoint,
                credential=AzureKeyCredential(self.settings.azure_search_key),
            )
            index = index_client.get_index(self.settings.azure_search_index_name)
            existing_names = {f.name for f in index.fields}
            if "is_anonymized" not in existing_names:
                index.fields.append(SearchField(
                    name="is_anonymized",
                    type=SearchFieldDataType.String,
                    filterable=True,
                    searchable=False,
                ))
                index_client.create_or_update_index(index)
                self.logger.info("Added 'is_anonymized' field to search index")
            else:
                self.logger.debug("'is_anonymized' field already exists in search index")
        except Exception as e:
            self.logger.warning(f"Could not ensure 'is_anonymized' index field: {e}")

    def _ensure_document_category_index_field(self) -> None:
        """Add 'document_category' filterable field to the Azure AI Search index if missing."""
        try:
            index_client = SearchIndexClient(
                endpoint=self.settings.azure_search_endpoint,
                credential=AzureKeyCredential(self.settings.azure_search_key),
            )
            index = index_client.get_index(self.settings.azure_search_index_name)
            existing_names = {f.name for f in index.fields}
            if "document_category" not in existing_names:
                index.fields.append(SearchField(
                    name="document_category",
                    type=SearchFieldDataType.String,
                    filterable=True,
                    searchable=False,
                ))
                index_client.create_or_update_index(index)
                self.logger.info("Added 'document_category' field to search index")
            else:
                self.logger.debug("'document_category' field already exists in search index")
        except Exception as e:
            self.logger.warning(f"Could not ensure 'document_category' index field: {e}")

    def _build_advanced_retriever(self) -> AdvancedRetriever:
        """Build the AdvancedRetriever based on current settings."""
        fast_llm = self.llm_provider.get_llm("fast")

        query_rewriter = (
            QueryRewriter(fast_llm, n_variants=3)
            if self.settings.retrieval_query_rewriting_enabled
            else None
        )

        reranker = None
        if self.settings.retrieval_reranking_enabled:
            if self.settings.cohere_enabled:
                reranker = CohereReranker(
                    self.settings.cohere_api_key,
                    self.settings.cohere_rerank_model,
                )
            else:
                reranker = LLMReranker(fast_llm)

        return AdvancedRetriever(
            vector_store=self.vector_store,
            query_rewriter=query_rewriter,
            reranker=reranker,
            candidate_count=self.settings.retrieval_candidate_count,
            top_k=self.settings.retrieval_top_k,
            hybrid_search_enabled=self.settings.retrieval_hybrid_search_enabled,
            query_rewriting_enabled=self.settings.retrieval_query_rewriting_enabled,
            reranking_enabled=self.settings.retrieval_reranking_enabled,
        )

    # =========================================================================
    # PUBLIC API - Facade methods that delegate to services
    # =========================================================================

    def ingest_and_index(self, uploaded_files: List, tags: List[str] = None, progress_callback=None) -> Dict:
        """
        Process and index multiple files with deduplication.

        Delegates to IngestService.

        Args:
            uploaded_files: List of uploaded file objects from Streamlit
            tags: Optional list of tags to apply to all files
            progress_callback: Optional callback function(current, total, status_message)

        Returns:
            Dictionary with results (processed, skipped, failed, details, duplicates)
        """
        return self.ingest_service.ingest_and_index(uploaded_files, tags, progress_callback)

    def ask(self, query: str) -> Tuple[str, List[Dict]]:
        """
        Query the RAG system and return answer with sources.

        Delegates to QueryService.

        Args:
            query: User's question

        Returns:
            Tuple of (answer, sources)
        """
        return self.query_service.ask(query)

    def ask_agent(self, query: str, chat_history: List[Dict] = None) -> Tuple[str, List[Dict]]:
        """
        Query the RAG system using the agentic approach with multi-step reasoning.

        Delegates to QueryService.

        Args:
            query: User's question
            chat_history: Optional list of previous messages for context

        Returns:
            Tuple of (answer, sources)
        """
        return self.query_service.ask_agent(query, chat_history)

    def generate_document_url(self, file_hash: str, expiry_hours: int = 1) -> Optional[str]:
        """
        Generate a time-limited SAS URL for document access.

        Delegates to QueryService (via get_document_view_url without page).

        Args:
            file_hash: SHA-256 hash of the file
            expiry_hours: Number of hours until URL expires

        Returns:
            SAS URL string or None if file not found
        """
        return self.query_service.get_document_view_url(file_hash, page=None, expiry_hours=expiry_hours)

    def get_document_view_url(self, file_hash: str, page: int = None, expiry_hours: int = 1) -> Optional[str]:
        """
        Get a viewable URL for a document, with optional page navigation for PDFs.

        Delegates to QueryService.

        Args:
            file_hash: SHA-256 hash of the file
            page: Optional page number for PDF navigation
            expiry_hours: Number of hours until URL expires

        Returns:
            URL string with optional #page=N fragment for PDFs
        """
        return self.query_service.get_document_view_url(file_hash, page, expiry_hours)

    def delete_file(self, file_hash: str) -> bool:
        """
        Delete file from all storage locations.

        Delegates to FileService.

        Args:
            file_hash: SHA-256 hash of the file to delete

        Returns:
            True if successful
        """
        return self.file_service.delete_file(file_hash)

    def replace_file(self, old_file_hash: str, file, step_callback=None) -> Dict:
        """
        Replace an existing document with a new version of the same file.

        Safe ordering: the NEW file is ingested first (its hash differs, so no
        collision). Only after a successful ingest is the OLD document deleted
        (chunks, blobs, graph, metadata). If the new ingest fails, the old
        document is left untouched — the user never ends up with nothing.

        Tags are carried over from the old document.

        Args:
            old_file_hash: hash of the document being replaced
            file: file-like object (``.name`` / ``.getvalue()`` / ``.seek()``)
            step_callback: optional per-step progress callback for SSE

        Returns:
            {'replaced': True, 'old_file_hash', 'new_file_hash', 'chunks'} on success.

        Raises:
            ValueError if the old document does not exist.
        """
        old_meta = self.file_service.metadata_repo.get_by_hash(old_file_hash)
        if not old_meta:
            raise ValueError(f"Document to replace not found: {old_file_hash}")

        carried_tags = old_meta.get("tags") or []

        # 1. Ingest the new version first (bypass the name-conflict check —
        #    we already know this overwrites the old doc).
        result = self.ingest_service._process_single_file(
            file, carried_tags, 1, 1,
            progress_callback=None,
            step_callback=step_callback,
            skip_conflict_check=True,
        )

        if result.get("status") != "processed":
            # New ingest failed → leave the old document intact.
            return {
                "replaced": False,
                "old_file_hash": old_file_hash,
                "reason": result.get("reason", "ingest_failed"),
                "message": result.get("message", "Failed to ingest the new version."),
            }

        new_hash = result.get("file_hash")

        # 2. Delete the old document. Best-effort: the new doc is already live,
        #    so a delete failure leaves an orphan, not data loss — log and go on.
        if new_hash and new_hash != old_file_hash:
            try:
                self.file_service.delete_file(old_file_hash)
            except Exception as e:
                self.logger.warning(
                    f"Replace: new version ingested but old {old_file_hash[:16]} "
                    f"could not be deleted (orphan): {e}"
                )

        return {
            "replaced": True,
            "old_file_hash": old_file_hash,
            "new_file_hash": new_hash,
            "chunks": result.get("chunks", 0),
        }

    def list_files(self, tags: Optional[List[str]] = None) -> List[Dict]:
        """
        List all uploaded files with optional tag filtering.

        Delegates to FileService.

        Args:
            tags: Optional list of tags to filter by

        Returns:
            List of file metadata dictionaries
        """
        return self.file_service.list_files(tags)

    def rename_file(self, file_hash: str, new_filename: str) -> Dict:
        """Relabel an existing document — content untouched. Delegates to FileService."""
        return self.file_service.rename_file(file_hash, new_filename)

    def update_file_tags(self, file_hash: str, tags: List[str]) -> bool:
        """
        Update tags for an existing file.

        Delegates to FileService.

        Args:
            file_hash: SHA-256 hash of the file
            tags: New list of tags

        Returns:
            True if successful
        """
        return self.file_service.update_file_tags(file_hash, tags)

    def search_files(self, **kwargs) -> Dict[str, Any]:
        """Advanced search with filtering, sorting, and pagination.

        Delegates to FileService.
        """
        return self.file_service.search_files(**kwargs)

    def bulk_delete_files(self, file_hashes: List[str]) -> Dict[str, Any]:
        """Delete multiple files (full 3-step cleanup each).

        Delegates to FileService.
        """
        return self.file_service.bulk_delete_files(file_hashes)

    def bulk_tag_files(self, file_hashes: List[str], tags: List[str]) -> Dict[str, Any]:
        """Merge tags into multiple files.

        Delegates to FileService.
        """
        return self.file_service.bulk_tag_files(file_hashes, tags)

    def process_single_duplicate(self, file, file_hash: str, action: str, new_tags: List[str] = None) -> Dict:
        """
        Handle a single duplicate file based on user action.

        Delegates to IngestService.

        Args:
            file: Uploaded file object
            file_hash: SHA-256 hash (from existing metadata)
            action: 'skip', 'update', or 'force'
            new_tags: New tags to add if action is 'update'

        Returns:
            Result dictionary with status and message
        """
        return self.ingest_service.process_single_duplicate(file, file_hash, action, new_tags)

    def store_generated_document_metadata(self, generation_result: Dict) -> None:
        """
        Store metadata for a generated document.

        Delegates to DocumentService.

        Args:
            generation_result: Result dictionary from document_generator.generate()
        """
        return self.document_service.store_generated_document_metadata(generation_result)

    @property
    def llm(self):
        """Convenience accessor used by agent tools that call orchestrator.llm.invoke(...)."""
        return self.llm_provider.get_llm("smart")

    # =========================================================================
    # Legacy compatibility methods (to be removed after full migration)
    # =========================================================================

    def _upload_to_blob(self, file, blob_name: str) -> str:
        """
        Legacy helper method - kept for backward compatibility.
        New code should use blob_repo.upload() directly.
        """
        file.seek(0)
        return self.blob_repo.upload(file.getvalue(), blob_name)
