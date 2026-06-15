"""Tests for core/agent/agent_executor.py"""

import json
from unittest.mock import MagicMock

from langchain_core.messages import AIMessage, ToolMessage

from core.agent.agent_executor import RAGAgent


def _make_agent(mock_orchestrator):
    return RAGAgent(llm=MagicMock(), orchestrator=mock_orchestrator)


def test_extract_response_includes_sources_from_get_client_overview(mock_orchestrator):
    """_extract_response builds SOURCES cards from get_client_overview's documents list"""
    agent = _make_agent(mock_orchestrator)

    tool_result = {
        "client_name": "Client 83",
        "client_id": "client_client_83",
        "documents": [
            {
                "id": "doc_hash_1",
                "label": "Document",
                "filename": "Client 83 Training.docx",
                "file_hash": "doc_hash_1",
                "view_url": "https://test.blob.core.windows.net/training.pdf",
            }
        ],
        "document_count": 1,
        "projects": [],
        "project_count": 0,
        "technologies": [],
        "technology_count": 0,
    }

    final_state = {
        "messages": [
            ToolMessage(content=json.dumps(tool_result), tool_call_id="call_1", name="get_client_overview"),
            AIMessage(content="Here is what we've done for Client 83."),
        ]
    }

    answer, sources = agent._extract_response(final_state)

    assert answer == "Here is what we've done for Client 83."
    assert len(sources) == 1
    assert sources[0]['filename'] == 'Client 83 Training.docx'
    assert sources[0]['file_hash'] == 'doc_hash_1'
    assert sources[0]['view_url'] == 'https://test.blob.core.windows.net/training.pdf'


def test_extract_response_skips_documents_without_file_hash(mock_orchestrator):
    """Documents missing file_hash/filename (e.g. error responses) should not produce sources"""
    agent = _make_agent(mock_orchestrator)

    tool_result = {
        "client_name": "Client 83",
        "documents": [
            {"id": "", "label": "Document", "filename": "", "file_hash": "", "view_url": None}
        ],
        "document_count": 1,
    }

    final_state = {
        "messages": [
            ToolMessage(content=json.dumps(tool_result), tool_call_id="call_1", name="get_client_overview"),
            AIMessage(content="No documents found."),
        ]
    }

    answer, sources = agent._extract_response(final_state)

    assert sources == []
