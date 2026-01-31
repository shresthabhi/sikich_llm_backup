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
        self.azure_openai_chat_deployment = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT")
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
        self.llm_temperature = 0

        # Logging Configuration
        self.log_level = os.getenv("SIKICH_LOG_LEVEL", "INFO")

        # Document Generation Configuration
        self.templates_dir = "templates"

        # Validate required settings
        self._validate()

    def _validate(self):
        """Validate that all required settings are present"""
        required = [
            ("AZURE_OPENAI_ENDPOINT", self.azure_openai_endpoint),
            ("AZURE_OPENAI_API_KEY", self.azure_openai_api_key),
            ("AZURE_OPENAI_CHAT_DEPLOYMENT", self.azure_openai_chat_deployment),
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
