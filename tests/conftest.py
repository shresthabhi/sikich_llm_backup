"""Pytest configuration and shared fixtures"""

import os
import sys
import pytest
from unittest.mock import MagicMock

# Add the project root to the path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


@pytest.fixture
def mock_env_vars(monkeypatch):
    """Set up mock environment variables for testing"""
    env_vars = {
        "AZURE_OPENAI_ENDPOINT": "https://test.openai.azure.com/",
        "AZURE_OPENAI_API_KEY": "test-api-key-12345",
        "AZURE_OPENAI_CHAT_DEPLOYMENT_SMART": "gpt-4-turbo",
        "AZURE_OPENAI_CHAT_DEPLOYMENT_FAST": "gpt-35-turbo",
        "AZURE_OPENAI_EMBEDDING_DEPLOYMENT": "text-embedding-3-large",
        "AZURE_SEARCH_ENDPOINT": "https://test.search.windows.net",
        "AZURE_SEARCH_KEY": "test-search-key-12345",
        "AZURE_SEARCH_INDEX_NAME": "test-index",
        "AZURE_STORAGE_CONNECTION_STRING": "DefaultEndpointsProtocol=https;AccountName=testaccount;AccountKey=testkey123==;EndpointSuffix=core.windows.net",
        "AZURE_STORAGE_CONTAINER": "test-container",
        "AZURE_METADATA_TABLE_NAME": "test_metadata",
        "SIKICH_LOG_LEVEL": "DEBUG",
    }

    for key, value in env_vars.items():
        monkeypatch.setenv(key, value)

    return env_vars


@pytest.fixture
def mock_azure_clients():
    """Create mock Azure service clients"""
    mocks = {
        'blob_service': MagicMock(),
        'table_service': MagicMock(),
        'search_client': MagicMock(),
        'openai_client': MagicMock(),
    }
    return mocks


@pytest.fixture
def sample_document():
    """Sample LangChain document for testing"""
    from langchain_core.documents import Document

    return Document(
        page_content="This is a test document about Azure RAG systems. It contains important information.",
        metadata={
            "source": "test.pdf",
            "page": 1,
            "file_hash": "abc123def456",
            "original_filename": "test_document.pdf"
        }
    )


@pytest.fixture
def sample_file_metadata():
    """Sample file metadata dictionary"""
    return {
        "file_hash": "abc123def456",
        "original_filename": "test_document.pdf",
        "file_type": "pdf",
        "file_size": 102400,
        "blob_name": "abc123def456.pdf",
        "upload_timestamp": "2026-02-01T10:00:00",
        "tags": ["test", "sample"],
        "status": "indexed",
        "chunk_ids": ["chunk1", "chunk2", "chunk3"],
    }


@pytest.fixture
def mock_orchestrator():
    """Create a mock orchestrator for agent tool testing"""
    mock = MagicMock()
    del mock.advanced_retriever
    mock.vector_store = MagicMock()
    mock.llm = MagicMock()
    mock.list_files = MagicMock(return_value=[])
    mock.get_document_view_url = MagicMock(return_value="https://test.blob.core.windows.net/test.pdf")
    return mock
