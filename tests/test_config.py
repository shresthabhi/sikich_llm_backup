"""Tests for core/config/settings.py"""

import pytest
import os
from unittest.mock import patch


def test_settings_initialization_with_all_env_vars(mock_env_vars):
    """Test Settings loads all environment variables correctly"""
    from core.config.settings import Settings

    settings = Settings()

    assert settings.azure_openai_endpoint == "https://test.openai.azure.com/"
    assert settings.azure_openai_api_key == "test-api-key-12345"
    assert settings.azure_openai_chat_deployment == "gpt-4"
    assert settings.azure_openai_embedding_deployment == "text-embedding-3-large"
    assert settings.azure_search_endpoint == "https://test.search.windows.net"
    assert settings.azure_search_key == "test-search-key-12345"
    assert settings.azure_search_index_name == "test-index"
    assert settings.azure_storage_connection_string.startswith("DefaultEndpointsProtocol=https")
    assert settings.azure_storage_container == "test-container"
    assert settings.azure_metadata_table_name == "test_metadata"
    assert settings.log_level == "DEBUG"


def test_settings_default_values(mock_env_vars):
    """Test Settings applies default values correctly"""
    from core.config.settings import Settings

    settings = Settings()

    # Test defaults
    assert settings.chunk_size == 1000
    assert settings.chunk_overlap == 150
    assert settings.llm_temperature == 0
    assert settings.templates_dir == "templates"
    assert settings.azure_openai_api_version == "2024-02-01"


def test_settings_validation_missing_required_vars(monkeypatch):
    """Test Settings raises ValueError when required env vars are missing"""
    from core.config.settings import Settings

    # Set only some env vars, missing AZURE_OPENAI_ENDPOINT
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-4")

    with pytest.raises(ValueError) as exc_info:
        Settings()

    assert "Missing required environment variables" in str(exc_info.value)
    assert "AZURE_OPENAI_ENDPOINT" in str(exc_info.value)


def test_settings_validation_empty_values(monkeypatch):
    """Test Settings treats empty strings as missing values"""
    from core.config.settings import Settings

    # Set required vars but with empty values
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "test-key")

    with pytest.raises(ValueError) as exc_info:
        Settings()

    assert "Missing required environment variables" in str(exc_info.value)


def test_get_storage_account_credentials_success(mock_env_vars):
    """Test parsing storage account credentials from connection string"""
    from core.config.settings import Settings

    settings = Settings()
    account_name, account_key = settings.get_storage_account_credentials()

    assert account_name == "testaccount"
    assert account_key == "testkey123=="


def test_get_storage_account_credentials_malformed(monkeypatch):
    """Test parsing with malformed connection string"""
    from core.config.settings import Settings

    # Set up minimal valid env vars
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://test.openai.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-4")
    monkeypatch.setenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding")
    monkeypatch.setenv("AZURE_SEARCH_ENDPOINT", "https://test.search.windows.net")
    monkeypatch.setenv("AZURE_SEARCH_KEY", "test-search-key")
    monkeypatch.setenv("AZURE_SEARCH_INDEX_NAME", "test-index")
    monkeypatch.setenv("AZURE_STORAGE_CONNECTION_STRING", "malformed-connection-string")

    settings = Settings()
    account_name, account_key = settings.get_storage_account_credentials()

    # Should return None, None for malformed string
    assert account_name is None
    assert account_key is None


def test_get_storage_account_credentials_none(monkeypatch):
    """Test parsing when connection string is None"""
    from core.config.settings import Settings

    # Mock _validate to prevent it from raising
    with patch.object(Settings, '_validate', return_value=None):
        settings = Settings()
        settings.azure_storage_connection_string = None

        account_name, account_key = settings.get_storage_account_credentials()

        assert account_name is None
        assert account_key is None


def test_settings_container_default_fallback(monkeypatch):
    """Test default value for container when not provided"""
    # Set all required vars except container
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://test.openai.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-4")
    monkeypatch.setenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding")
    monkeypatch.setenv("AZURE_SEARCH_ENDPOINT", "https://test.search.windows.net")
    monkeypatch.setenv("AZURE_SEARCH_KEY", "test-search-key")
    monkeypatch.setenv("AZURE_SEARCH_INDEX_NAME", "test-index")
    monkeypatch.setenv("AZURE_STORAGE_CONNECTION_STRING", "DefaultEndpointsProtocol=https;AccountName=test;AccountKey=key==;")

    from core.config.settings import Settings
    settings = Settings()

    # Should use default value "landing"
    assert settings.azure_storage_container == "landing"


def test_settings_log_level_default(monkeypatch):
    """Test log level defaults to INFO when not set"""
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://test.openai.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-4")
    monkeypatch.setenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding")
    monkeypatch.setenv("AZURE_SEARCH_ENDPOINT", "https://test.search.windows.net")
    monkeypatch.setenv("AZURE_SEARCH_KEY", "test-search-key")
    monkeypatch.setenv("AZURE_SEARCH_INDEX_NAME", "test-index")
    monkeypatch.setenv("AZURE_STORAGE_CONNECTION_STRING", "DefaultEndpointsProtocol=https;AccountName=test;AccountKey=key==;")

    from core.config.settings import Settings
    settings = Settings()

    assert settings.log_level == "INFO"
