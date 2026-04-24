"""Centralized configuration settings"""

import os
from typing import Optional


class Settings:
    """
    Centralized configuration management for all Azure services and system settings.

    All environment variables are loaded here, making it easy to:
    - See all configuration in one place
    - Mock settings for testing
    - Add validation for required settings
    """

    def __init__(self):
        """Initialize settings from environment variables"""
        # Azure OpenAI Configuration
        self.azure_openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        self.azure_openai_api_key = os.getenv("AZURE_OPENAI_API_KEY")
        self.azure_openai_chat_deployment_smart = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_SMART", "gpt-4")
        self.azure_openai_chat_deployment_fast = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_FAST", "gpt-35-turbo")
        self.azure_openai_embedding_deployment = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
        self.azure_openai_api_version = "2024-02-01"

        # Azure AI Search Configuration
        self.azure_search_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
        self.azure_search_key = os.getenv("AZURE_SEARCH_KEY")
        self.azure_search_index_name = os.getenv("AZURE_SEARCH_INDEX_NAME")

        # Azure Storage Configuration
        self.azure_storage_connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
        self.azure_storage_container = os.getenv("AZURE_STORAGE_CONTAINER", "landing")
        self.azure_metadata_table_name = os.getenv("AZURE_METADATA_TABLE_NAME", "file_metadata")

        # Text Processing Configuration
        self.chunk_size = 1000
        self.chunk_overlap = 150

        # LLM Configuration
        self.llm_temperature = float(os.getenv("LLM_TEMPERATURE", "0"))
        self.max_tool_calls = int(os.getenv("MAX_TOOL_CALLS", "5"))

        # Logging Configuration
        self.log_level = os.getenv("SIKICH_LOG_LEVEL", "INFO")

        # Agent observability
        self.agent_trace_level = os.getenv("AGENT_TRACE_LEVEL", "full").lower()
        if self.agent_trace_level not in ("full", "concise", "none"):
            self.agent_trace_level = "full"

        # Azure Cosmos DB Gremlin (Graph) Configuration -- optional
        self.cosmos_gremlin_endpoint = os.getenv("COSMOS_GREMLIN_ENDPOINT")
        self.cosmos_gremlin_key = os.getenv("COSMOS_GREMLIN_KEY")
        self.cosmos_gremlin_database = os.getenv("COSMOS_GREMLIN_DATABASE", "sikich-graph-db")
        self.cosmos_gremlin_graph = os.getenv("COSMOS_GREMLIN_GRAPH", "documents")
        self.cosmos_gremlin_anon_graph = os.getenv("COSMOS_GREMLIN_ANON_GRAPH", "anonymized_documents")

        # Anonymization
        self.anonymization_enabled = os.getenv("ANONYMIZATION_ENABLED", "true").lower() == "true"
        self.spacy_model = os.getenv("SPACY_MODEL", "en_core_web_lg")
        self.known_names_table = os.getenv("KNOWN_NAMES_TABLE", "knownclientnames")
        self.redact_names_table = os.getenv("REDACT_NAMES_TABLE", "redactnames")
        self.dnr_names_table = os.getenv("DNR_NAMES_TABLE", "donotredactnames")
        self.anonymization_mapping_table = os.getenv("ANONYMIZATION_MAPPING_TABLE", "anonymizationmappings")
        self.llm_extraction_enabled = os.getenv("ANONYMIZATION_LLM_EXTRACTION_ENABLED", "false").lower() == "true"
        self.job_history_table = os.getenv("JOB_HISTORY_TABLE", "jobhistory")

        # Advanced Retrieval Configuration
        self.retrieval_query_rewriting_enabled = os.getenv("RETRIEVAL_QUERY_REWRITING_ENABLED", "true").lower() == "true"
        self.retrieval_hybrid_search_enabled = os.getenv("RETRIEVAL_HYBRID_SEARCH_ENABLED", "true").lower() == "true"
        self.retrieval_reranking_enabled = os.getenv("RETRIEVAL_RERANKING_ENABLED", "false").lower() == "true"
        self.retrieval_candidate_count = int(os.getenv("RETRIEVAL_CANDIDATE_COUNT", "50"))
        self.retrieval_top_k = int(os.getenv("RETRIEVAL_TOP_K", "10"))

        # Entity Extraction & Enrichment Text Limits
        self.entity_extraction_chars = int(os.getenv("ENTITY_EXTRACTION_CHARS", "20000"))
        self.summary_short_chars = int(os.getenv("SUMMARY_SHORT_CHARS", "8000"))
        self.summary_long_chars = int(os.getenv("SUMMARY_LONG_CHARS", "16000"))
        self.cohere_api_key = os.getenv("COHERE_API_KEY")
        self.cohere_rerank_model = os.getenv("COHERE_RERANK_MODEL", "rerank-english-v3.0")

        # Azure AI Document Intelligence (optional — table-aware PDF extraction)
        self.azure_doc_intelligence_endpoint = os.getenv("AZURE_DOC_INTELLIGENCE_ENDPOINT")
        self.azure_doc_intelligence_key = os.getenv("AZURE_DOC_INTELLIGENCE_KEY")

        # Document Generation Configuration
        self.templates_dir = "templates"
        self.docgen_templates_table = os.getenv("DOCGEN_TEMPLATES_TABLE", "docgentemplates")

        # Presentation Generator Configuration
        self.presentations_container = os.getenv("PRESENTATIONS_CONTAINER", "presentations")
        self.presentations_table = os.getenv("PRESENTATIONS_TABLE", "presentationtemplates")
        self.presentations_deck_ttl_hours = int(os.getenv("PRESENTATIONS_DECK_TTL_HOURS", "48"))

        # Validate required settings
        self._validate()

    def _validate(self):
        """Validate that all required settings are present"""
        required = [
            ("AZURE_OPENAI_ENDPOINT", self.azure_openai_endpoint),
            ("AZURE_OPENAI_API_KEY", self.azure_openai_api_key),
            ("AZURE_OPENAI_CHAT_DEPLOYMENT_SMART", self.azure_openai_chat_deployment_smart),
            ("AZURE_OPENAI_CHAT_DEPLOYMENT_FAST", self.azure_openai_chat_deployment_fast),
            ("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", self.azure_openai_embedding_deployment),
            ("AZURE_SEARCH_ENDPOINT", self.azure_search_endpoint),
            ("AZURE_SEARCH_KEY", self.azure_search_key),
            ("AZURE_SEARCH_INDEX_NAME", self.azure_search_index_name),
            ("AZURE_STORAGE_CONNECTION_STRING", self.azure_storage_connection_string),
        ]

        missing = [name for name, value in required if not value]

        if missing:
            raise ValueError(
                f"Missing required environment variables: {', '.join(missing)}. "
                f"Please check your .env file."
            )

    @property
    def graph_enabled(self) -> bool:
        """True when Cosmos Gremlin endpoint and key are both configured."""
        return bool(self.cosmos_gremlin_endpoint and self.cosmos_gremlin_key)

    @property
    def doc_intelligence_enabled(self) -> bool:
        """True when Azure Document Intelligence endpoint and key are both configured."""
        return bool(self.azure_doc_intelligence_endpoint and self.azure_doc_intelligence_key)

    @property
    def cohere_enabled(self) -> bool:
        """True when a Cohere API key is configured."""
        return bool(self.cohere_api_key)

    def get_storage_account_credentials(self) -> tuple[Optional[str], Optional[str]]:
        """
        Parse storage account name and key from connection string.

        Returns:
            Tuple of (account_name, account_key)
        """
        if not self.azure_storage_connection_string:
            return None, None

        account_name = None
        account_key = None

        for part in self.azure_storage_connection_string.split(';'):
            if part.startswith('AccountName='):
                account_name = part.split('=', 1)[1]
            elif part.startswith('AccountKey='):
                account_key = part.split('=', 1)[1]

        return account_name, account_key
