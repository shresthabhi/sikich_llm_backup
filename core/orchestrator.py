"""
Enhanced Azure RAG Orchestrator (Refactored)

This orchestrator now acts as a FACADE that delegates to specialized services.
All business logic is encapsulated in the service layer.

Migration note: This is the new modular architecture. The old monolithic
orchestrator.py will be replaced after testing.
"""

from typing import Any, List, Dict, Tuple, Optional
from azure.storage.blob import BlobServiceClient
from langchain_openai import AzureOpenAIEmbeddings, AzureChatOpenAI
from langchain_community.vectorstores import AzureSearch
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Configuration and repositories
from .config import Settings
from .repositories import (
    AzureTableMetadataRepository,
    AzureBlobRepository
)

# Services
from .services import (
    IngestService,
    QueryService,
    FileService,
    DocumentService
)

# Utilities
from .repositories.metadata_manager import FileMetadataManager
from .processing.file_processor import MultiFormatProcessor
from .processing.deduplication import DeduplicationService
from .utils.logger import setup_logger


class EnhancedAzureRAGOrchestrator:
    """
    Main orchestrator for RAG operations.

    This class now acts as a FACADE that:
    1. Initializes all dependencies (Azure services, repositories, services)
    2. Provides a stable public API that delegates to services
    3. Maintains backward compatibility with existing callers (app.py, agent tools)

    The actual business logic lives in the service layer under core/services/.
    """

    def __init__(self):
        """Initialize all Azure services, repositories, and business services"""

        # Initialize logger
        self.logger = setup_logger("orchestrator")
        self.logger.info("Initializing EnhancedAzureRAGOrchestrator (Refactored)")

        # Load centralized configuration
        self.settings = Settings()
        self.logger.info("Configuration loaded and validated")

        # Initialize Azure OpenAI Embeddings
        self.embeddings = AzureOpenAIEmbeddings(
            azure_deployment=self.settings.azure_openai_embedding_deployment,
            azure_endpoint=self.settings.azure_openai_endpoint,
            api_key=self.settings.azure_openai_api_key,
            openai_api_version=self.settings.azure_openai_api_version
        )

        # Initialize Azure AI Search (Vector Store)
        self.vector_store = AzureSearch(
            azure_search_endpoint=self.settings.azure_search_endpoint,
            azure_search_key=self.settings.azure_search_key,
            index_name=self.settings.azure_search_index_name,
            embedding_function=self.embeddings.embed_query,
        )

        # Initialize LLM
        self.llm = AzureChatOpenAI(
            azure_deployment=self.settings.azure_openai_chat_deployment,
            api_version=self.settings.azure_openai_api_version,
            azure_endpoint=self.settings.azure_openai_endpoint,
            api_key=self.settings.azure_openai_api_key,
            temperature=self.settings.llm_temperature
        )

        # Initialize text splitter
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap
        )

        # Initialize blob storage client
        self.blob_service = BlobServiceClient.from_connection_string(
            self.settings.azure_storage_connection_string
        )
        self.container_name = self.settings.azure_storage_container

        # Initialize legacy managers (for backward compatibility)
        self.metadata_manager = FileMetadataManager(
            connection_string=self.settings.azure_storage_connection_string,
            table_name=self.settings.azure_metadata_table_name
        )
        self.file_processor = MultiFormatProcessor()
        self.dedup_service = DeduplicationService(self.metadata_manager)

        # Initialize repositories (new architecture)
        self.metadata_repo = AzureTableMetadataRepository(
            connection_string=self.settings.azure_storage_connection_string,
            table_name=self.settings.azure_metadata_table_name
        )
        self.blob_repo = AzureBlobRepository(
            blob_service_client=self.blob_service,
            container_name=self.container_name
        )

        # Initialize services (new architecture)
        self.ingest_service = IngestService(
            metadata_repo=self.metadata_repo,
            blob_repo=self.blob_repo,
            vector_store=self.vector_store,
            text_splitter=self.text_splitter,
            file_processor=self.file_processor,
            dedup_service=self.dedup_service
        )

        self.query_service = QueryService(
            vector_store=self.vector_store,
            llm=self.llm,
            metadata_repo=self.metadata_repo,
            blob_repo=self.blob_repo
        )
        # Set orchestrator reference for agent initialization
        self.query_service.set_orchestrator(self)

        self.file_service = FileService(
            metadata_repo=self.metadata_repo,
            blob_repo=self.blob_repo,
            vector_store=self.vector_store
        )

        # Initialize document generation system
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

        self.logger.info("EnhancedAzureRAGOrchestrator initialization complete")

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
