"""Tests for import integrity and module loading"""

import pytest
import sys
import os


def test_import_config_settings():
    """Test core.config.settings imports without errors"""
    from core.config import settings
    from core.config.settings import Settings

    assert Settings is not None


def test_import_logger():
    """Test core.utils.logger imports without errors"""
    from core.utils import logger
    from core.utils.logger import setup_logger, default_logger

    assert setup_logger is not None
    assert default_logger is not None


def test_import_deduplication():
    """Test core.processing.deduplication imports without errors"""
    from core.processing.deduplication import DeduplicationService

    assert DeduplicationService is not None


def test_import_file_processor():
    """Test core.processing.file_processor imports without errors"""
    from core.processing.file_processor import MultiFormatProcessor

    assert MultiFormatProcessor is not None


def test_import_agent_tools():
    """Test core.agent.tools imports without errors"""
    from core.agent.tools import (
        search_documents,
        list_files,
        get_file_info,
        compare_documents,
        summarize_document,
        list_templates,
        generate_document,
        extract_sow_variables,
        ALL_TOOLS
    )

    assert len(ALL_TOOLS) > 0


def test_import_agent_prompts():
    """Test core.agent.prompts imports without errors"""
    from core.agent.prompts import AGENT_SYSTEM_PROMPT

    assert AGENT_SYSTEM_PROMPT is not None
    assert len(AGENT_SYSTEM_PROMPT) > 0


def test_import_agent_executor():
    """Test core.agent.agent_executor imports without errors"""
    from core.agent.agent_executor import RAGAgent, AgentState

    assert RAGAgent is not None
    assert AgentState is not None


def test_import_orchestrator(mock_env_vars):
    """Test orchestrator imports without errors (with mocked env)"""
    # Note: This will fail to initialize without Azure services, but import should work
    try:
        from core.orchestrator import EnhancedAzureRAGOrchestrator
        assert EnhancedAzureRAGOrchestrator is not None
    except ImportError as e:
        pytest.fail(f"Import failed: {e}")


def test_import_repositories():
    """Test repository imports"""
    from core.repositories.base_repository import BaseRepository
    from core.repositories.metadata_repository import AzureTableMetadataRepository
    from core.repositories.blob_repository import AzureBlobRepository

    assert BaseRepository is not None
    assert AzureTableMetadataRepository is not None
    assert AzureBlobRepository is not None


def test_import_services():
    """Test service layer imports"""
    from core.services.base_service import BaseService
    from core.services.ingest_service import IngestService
    from core.services.query_service import QueryService
    from core.services.file_service import FileService
    from core.services.document_service import DocumentService

    assert BaseService is not None
    assert IngestService is not None
    assert QueryService is not None
    assert FileService is not None
    assert DocumentService is not None


def test_import_document_generation():
    """Test document generation imports"""
    from core.document_generation.template_manager import TemplateManager
    from core.document_generation.document_generator import DocumentGenerator
    from core.document_generation.variable_collector import VariableCollector

    assert TemplateManager is not None
    assert DocumentGenerator is not None
    assert VariableCollector is not None


def test_import_api_main():
    """Test API main module imports"""
    from api.main import app

    assert app is not None


def test_import_api_schemas():
    """Test API schema imports"""
    from api.schemas.query import QueryRequest, QueryResponse
    from api.schemas.documents import DocumentUploadResponse
    from api.schemas.responses import ErrorResponse, SuccessResponse

    assert QueryRequest is not None
    assert QueryResponse is not None
    assert DocumentUploadResponse is not None
    assert ErrorResponse is not None
    assert SuccessResponse is not None


def test_import_api_routers():
    """Test API router imports"""
    from api.routers.query import router as query_router
    from api.routers.documents import router as docs_router
    from api.routers.health import router as health_router
    from api.routers.templates import router as templates_router

    assert query_router is not None
    assert docs_router is not None
    assert health_router is not None
    assert templates_router is not None


def test_import_api_dependencies():
    """Test API dependencies imports"""
    from api.dependencies import get_orchestrator

    assert get_orchestrator is not None


def test_no_circular_imports():
    """Test that there are no circular import issues"""
    # This test will fail if there are circular imports
    import core.config.settings
    import core.utils.logger
    import core.processing.deduplication
    import core.processing.file_processor
    import core.agent.tools
    import core.agent.prompts

    # If we get here without errors, no circular imports detected
    assert True


def test_langchain_dependencies_available():
    """Test that required LangChain packages are available"""
    import langchain
    import langchain_core
    import langchain_community
    import langchain_openai
    import langgraph

    assert langchain is not None
    assert langchain_core is not None
    assert langchain_community is not None
    assert langchain_openai is not None
    assert langgraph is not None


def test_azure_dependencies_available():
    """Test that required Azure packages are available"""
    import azure.storage.blob
    import azure.data.tables
    import azure.search.documents
    import azure.core

    assert azure.storage.blob is not None
    assert azure.data.tables is not None
    assert azure.search.documents is not None
    assert azure.core is not None


def test_streamlit_available():
    """Test that Streamlit is available"""
    import streamlit

    assert streamlit is not None


def test_fastapi_available():
    """Test that FastAPI and dependencies are available"""
    import fastapi
    import uvicorn
    import pydantic

    assert fastapi is not None
    assert uvicorn is not None
    assert pydantic is not None


def test_document_processing_dependencies():
    """Test document processing dependencies are available"""
    import pypdf
    from docx import Document as DocxDocument
    import openpyxl

    assert pypdf is not None
    assert DocxDocument is not None
    assert openpyxl is not None


def test_python_version():
    """Test Python version is 3.12.x"""
    assert sys.version_info.major == 3
    assert sys.version_info.minor == 12
