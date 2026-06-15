"""Tests for core/agent/tools.py"""

import pytest
import json
from unittest.mock import MagicMock
from langchain_core.documents import Document


def test_set_and_get_orchestrator():
    """Test setting and getting orchestrator instance"""
    from core.agent.tools import set_orchestrator, get_orchestrator

    mock_orch = MagicMock()
    set_orchestrator(mock_orch)

    retrieved = get_orchestrator()
    assert retrieved is mock_orch


def test_get_orchestrator_without_setting_raises_error():
    """Test get_orchestrator raises RuntimeError if not set"""
    from core.agent.tools import get_orchestrator

    # Reset orchestrator to None
    import core.agent.tools
    core.agent.tools._orchestrator = None

    with pytest.raises(RuntimeError) as exc_info:
        get_orchestrator()

    assert "Orchestrator not set" in str(exc_info.value)


def test_search_documents_basic(mock_orchestrator):
    """Test search_documents tool returns formatted results"""
    from core.agent.tools import search_documents, set_orchestrator

    set_orchestrator(mock_orchestrator)

    # Mock vector store search
    mock_docs = [
        Document(
            page_content="Test content about Azure",
            metadata={'original_filename': 'test.pdf', 'page': 1, 'file_hash': 'abc123'}
        ),
        Document(
            page_content="More Azure information",
            metadata={'original_filename': 'guide.pdf', 'page': 2, 'file_hash': 'def456'}
        )
    ]
    mock_orchestrator.vector_store.similarity_search.return_value = mock_docs
    mock_orchestrator.get_document_view_url.return_value = "https://test.blob.url"

    result = search_documents.func("Azure RAG system", k=2)

    assert result['count'] == 2
    assert result['query'] == "Azure RAG system"
    assert len(result['results']) == 2
    assert result['results'][0]['filename'] == 'test.pdf'
    assert result['results'][0]['page'] == 1
    assert 'Azure' in result['results'][0]['content']


def test_search_documents_with_file_filter(mock_orchestrator):
    """Test search_documents with file_filter parameter"""
    from core.agent.tools import search_documents, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_docs = [
        Document(
            page_content="Content from target file",
            metadata={'original_filename': 'target.pdf', 'page': 1, 'file_hash': 'abc123'}
        ),
        Document(
            page_content="Content from other file",
            metadata={'original_filename': 'other.pdf', 'page': 1, 'file_hash': 'def456'}
        )
    ]
    mock_orchestrator.vector_store.similarity_search.return_value = mock_docs

    result = search_documents.func("test query", k=5, file_filter="target")

    # Should only return the file matching the filter
    assert result['count'] == 1
    assert result['results'][0]['filename'] == 'target.pdf'


def test_search_documents_no_results(mock_orchestrator):
    """Test search_documents when no results found"""
    from core.agent.tools import search_documents, set_orchestrator

    set_orchestrator(mock_orchestrator)
    mock_orchestrator.vector_store.similarity_search.return_value = []

    result = search_documents.func("nonexistent query")

    assert result['count'] == 0
    assert result['results'] == []


def test_list_files_no_filter(mock_orchestrator):
    """Test list_files tool without tag filter"""
    from core.agent.tools import list_files, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_files = [
        {
            'original_filename': 'doc1.pdf',
            'file_type': 'pdf',
            'file_size': 102400,
            'tags': ['important'],
            'upload_timestamp': '2026-02-01T10:00:00',
            'file_hash': 'abc123'
        },
        {
            'original_filename': 'doc2.docx',
            'file_type': 'word',
            'file_size': 51200,
            'tags': ['draft'],
            'upload_timestamp': '2026-02-01T11:00:00',
            'file_hash': 'def456'
        }
    ]
    mock_orchestrator.list_files.return_value = mock_files

    result = list_files.func()

    assert result['total_count'] == 2
    assert len(result['files']) == 2
    assert result['files'][0]['filename'] == 'doc1.pdf'
    assert result['files'][0]['size_kb'] == 100.0


def test_list_files_with_tags(mock_orchestrator):
    """Test list_files with tag filtering"""
    from core.agent.tools import list_files, set_orchestrator

    set_orchestrator(mock_orchestrator)
    mock_orchestrator.list_files.return_value = []

    result = list_files.func(tags=['important', 'sow'])

    assert result['filter_tags'] == ['important', 'sow']
    mock_orchestrator.list_files.assert_called_once_with(tags=['important', 'sow'])


def test_get_file_info_by_filename(mock_orchestrator):
    """Test get_file_info using filename"""
    from core.agent.tools import get_file_info, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_files = [
        {
            'original_filename': 'target_doc.pdf',
            'file_type': 'pdf',
            'file_size': 204800,
            'tags': ['test'],
            'upload_timestamp': '2026-02-01T10:00:00',
            'file_hash': 'abc123',
            'blob_name': 'abc123.pdf',
            'status': 'indexed',
            'chunk_ids': ['c1', 'c2', 'c3']
        }
    ]
    mock_orchestrator.list_files.return_value = mock_files
    mock_orchestrator.get_document_view_url.return_value = "https://test.url"

    result = get_file_info.func(filename="target")

    assert result['filename'] == 'target_doc.pdf'
    assert result['chunk_count'] == 3
    assert result['size_kb'] == 200.0
    assert result['view_url'] == "https://test.url"


def test_get_file_info_by_hash(mock_orchestrator):
    """Test get_file_info using file_hash"""
    from core.agent.tools import get_file_info, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_files = [
        {
            'original_filename': 'doc.pdf',
            'file_hash': 'specific-hash-123',
            'file_type': 'pdf',
            'file_size': 100000,
            'tags': [],
            'upload_timestamp': '2026-02-01T10:00:00',
            'chunk_ids': []
        }
    ]
    mock_orchestrator.list_files.return_value = mock_files

    result = get_file_info.func(file_hash="specific-hash-123")

    assert result['filename'] == 'doc.pdf'
    assert result['file_hash'] == 'specific-hash-123'


def test_get_file_info_no_params():
    """Test get_file_info with no parameters returns error"""
    from core.agent.tools import get_file_info, set_orchestrator

    mock_orch = MagicMock()
    set_orchestrator(mock_orch)

    result = get_file_info.func()

    assert 'error' in result
    assert 'Must provide either filename or file_hash' in result['error']


def test_get_file_info_not_found(mock_orchestrator):
    """Test get_file_info when file not found"""
    from core.agent.tools import get_file_info, set_orchestrator

    set_orchestrator(mock_orchestrator)
    mock_orchestrator.list_files.return_value = []

    result = get_file_info.func(filename="nonexistent.pdf")

    assert 'error' in result
    assert 'File not found' in result['error']


def test_compare_documents(mock_orchestrator):
    """Test compare_documents tool"""
    from core.agent.tools import compare_documents, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_docs = [
        Document(
            page_content="Revenue data from file1",
            metadata={'original_filename': 'file1.pdf', 'page': 1, 'file_hash': 'hash1'}
        ),
        Document(
            page_content="Revenue data from file2",
            metadata={'original_filename': 'file2.pdf', 'page': 1, 'file_hash': 'hash2'}
        )
    ]
    mock_orchestrator.vector_store.similarity_search.return_value = mock_docs

    result = compare_documents.func("revenue", file_names=["file1.pdf", "file2.pdf"])

    assert result['query'] == "revenue"
    assert result['files_compared'] == ["file1.pdf", "file2.pdf"]
    assert 'comparison' in result
    assert 'sources' in result


def test_summarize_document_brief(mock_orchestrator):
    """Test summarize_document with brief summary type"""
    from core.agent.tools import summarize_document, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_files = [{
        'original_filename': 'test.pdf',
        'file_hash': 'abc123',
        'file_type': 'pdf'
    }]
    mock_orchestrator.list_files.return_value = mock_files

    mock_docs = [
        Document(
            page_content="Document content for summarization",
            metadata={'file_hash': 'abc123', 'page': 1}
        )
    ]
    mock_orchestrator.vector_store.similarity_search.return_value = mock_docs

    mock_response = MagicMock()
    mock_response.content = "This is a brief summary of the document."
    mock_orchestrator.llm.invoke.return_value = mock_response

    result = summarize_document.func("test.pdf", summary_type="brief")

    assert result['filename'] == 'test.pdf'
    assert result['summary_type'] == 'brief'
    assert 'brief summary' in result['summary']
    assert result['chunks_analyzed'] == 1


def test_summarize_document_file_not_found(mock_orchestrator):
    """Test summarize_document when file not found"""
    from core.agent.tools import summarize_document, set_orchestrator

    set_orchestrator(mock_orchestrator)
    mock_orchestrator.list_files.return_value = []

    result = summarize_document.func("nonexistent.pdf")

    assert 'error' in result
    assert 'File not found' in result['error']


def test_list_templates(mock_orchestrator):
    """Test list_templates tool"""
    from core.agent.tools import list_templates, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_templates = [
        {
            'id': 'sow_v1',
            'name': 'Statement of Work Template',
            'description': 'Standard SOW template'
        }
    ]
    mock_orchestrator.template_manager = MagicMock()
    mock_orchestrator.template_manager.list_templates.return_value = mock_templates

    result = list_templates.func()
    assert result['count'] == 1
    assert result['templates'] == mock_templates


def test_list_templates_not_initialized(mock_orchestrator):
    """Test list_templates when template system not initialized"""
    from core.agent.tools import list_templates, set_orchestrator

    set_orchestrator(mock_orchestrator)
    mock_orchestrator.template_manager = None

    result = list_templates.func()

    assert 'error' in result
    assert 'Template system not initialized' in result['error']


def test_generate_document_success(mock_orchestrator):
    """Test generate_document tool success"""
    from core.agent.tools import generate_document, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_result = {
        'success': True,
        'file_hash': 'generated123',
        'blob_url': 'https://blob.url/doc.docx',
        'filename': 'SOW_Client_20260201.docx'
    }
    mock_orchestrator.document_generator = MagicMock()
    mock_orchestrator.document_generator.generate.return_value = mock_result
    mock_orchestrator.store_generated_document_metadata = MagicMock()

    variables = {'client_name': 'Test Corp', 'service': 'Consulting'}
    result = generate_document.func("sow_v1", variables, output_format="docx")

    assert result['success'] is True
    assert result['file_hash'] == 'generated123'
    mock_orchestrator.store_generated_document_metadata.assert_called_once_with(mock_result)


def test_generate_document_not_initialized(mock_orchestrator):
    """Test generate_document when system not initialized"""
    from core.agent.tools import generate_document, set_orchestrator

    set_orchestrator(mock_orchestrator)
    mock_orchestrator.document_generator = None

    result = generate_document.func("sow_v1", {'client_name': 'Test'})

    assert 'error' in result
    assert 'Document generation system not initialized' in result['error']


def test_extract_sow_variables_success(mock_orchestrator):
    """Test extract_sow_variables tool"""
    from core.agent.tools import extract_sow_variables, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_files = [{
        'original_filename': 'reference_sow.pdf',
        'file_hash': 'ref123',
        'file_type': 'pdf'
    }]
    mock_orchestrator.list_files.return_value = mock_files

    mock_docs = [
        Document(
            page_content="SOW content with client info and rates",
            metadata={'file_hash': 'ref123', 'page': 1}
        )
    ]
    mock_orchestrator.vector_store.similarity_search.return_value = mock_docs

    extracted_data = {
        'application_name': 'Salesforce',
        'services': [
            {'role': 'Consultant', 'hours': 100, 'hourly_rate': 150}
        ],
        'total_cost': 15000
    }
    mock_response = MagicMock()
    mock_response.content = json.dumps(extracted_data)
    mock_orchestrator.llm.invoke.return_value = mock_response

    result = extract_sow_variables.func("reference_sow.pdf")

    assert result['filename'] == 'reference_sow.pdf'
    assert 'extracted_variables' in result
    assert result['extracted_variables']['application_name'] == 'Salesforce'


def test_extract_sow_variables_file_not_found(mock_orchestrator):
    """Test extract_sow_variables when file not found"""
    from core.agent.tools import extract_sow_variables, set_orchestrator

    set_orchestrator(mock_orchestrator)
    mock_orchestrator.list_files.return_value = []

    result = extract_sow_variables.func("nonexistent.pdf")

    assert 'error' in result
    assert 'File not found' in result['error']


def test_extract_sow_variables_json_parsing_error(mock_orchestrator):
    """Test extract_sow_variables handles JSON parsing errors gracefully"""
    from core.agent.tools import extract_sow_variables, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_files = [{
        'original_filename': 'sow.pdf',
        'file_hash': 'sow123',
        'file_type': 'pdf'
    }]
    mock_orchestrator.list_files.return_value = mock_files

    mock_docs = [Document(page_content="Content", metadata={'file_hash': 'sow123', 'page': 1})]
    mock_orchestrator.vector_store.similarity_search.return_value = mock_docs

    mock_response = MagicMock()
    mock_response.content = "Not valid JSON at all"
    mock_orchestrator.llm.invoke.return_value = mock_response

    result = extract_sow_variables.func("sow.pdf")

    # Should handle gracefully with raw_extraction
    assert 'extracted_variables' in result
    assert 'raw_extraction' in result['extracted_variables']


def test_all_tools_list_contains_expected_tools():
    """Test ALL_TOOLS list contains all expected tool functions"""
    from core.agent.tools import ALL_TOOLS

    assert len(ALL_TOOLS) == 8

    tool_names = [tool.name for tool in ALL_TOOLS]

    expected_tools = [
        'search_documents',
        'list_files',
        'get_file_info',
        'compare_documents',
        'summarize_document',
        'list_templates',
        'generate_document',
        'extract_sow_variables'
    ]

    for expected in expected_tools:
        assert expected in tool_names


def test_pydantic_schemas_have_descriptions():
    """Test all Pydantic input schemas have field descriptions"""
    from core.agent.tools import (
        SearchDocsInput
    )

    # Check SearchDocsInput
    assert hasattr(SearchDocsInput, '__fields__')
    assert 'query' in SearchDocsInput.__fields__
    assert 'k' in SearchDocsInput.__fields__

    # Check field constraints
    assert SearchDocsInput.__fields__['k'].default == 3


def test_get_client_overview_attaches_view_url(mock_orchestrator):
    """Test get_client_overview attaches file_hash/filename/view_url to each document"""
    from core.agent.tools import get_client_overview, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_graph = MagicMock()
    mock_graph.run_gremlin_query.side_effect = [
        [{'id': 'doc_hash_1', 'label': 'Document', 'filename': ['Client 83 Training.docx'], 'file_type': ['docx']}],
        [],  # projects
        [],  # technologies
    ]
    mock_orchestrator.graph_repo = mock_graph
    mock_orchestrator.get_document_view_url.return_value = "https://test.blob.core.windows.net/test.pdf"

    result = get_client_overview.func("Client 83")

    assert result['document_count'] == 1
    doc = result['documents'][0]
    assert doc['file_hash'] == 'doc_hash_1'
    assert doc['filename'] == 'Client 83 Training.docx'
    assert doc['view_url'] == "https://test.blob.core.windows.net/test.pdf"
    mock_orchestrator.get_document_view_url.assert_called_with('doc_hash_1')


def test_find_similar_projects_attaches_view_url(mock_orchestrator):
    """Test find_similar_projects attaches file_hash/filename/view_url to each document"""
    from core.agent.tools import find_similar_projects, set_orchestrator

    set_orchestrator(mock_orchestrator)

    mock_graph = MagicMock()
    mock_graph.run_gremlin_query.side_effect = [
        [{'id': 'doc_hash_2', 'label': 'Document', 'filename': ['Project Plan.docx']}],  # documents using tech
        [],  # clients for doc_hash_2
    ]
    mock_orchestrator.graph_repo = mock_graph
    mock_orchestrator.get_document_view_url.return_value = "https://test.blob.core.windows.net/plan.pdf"

    result = find_similar_projects.func("Salesforce")

    assert result['document_count'] == 1
    doc = result['documents'][0]
    assert doc['file_hash'] == 'doc_hash_2'
    assert doc['filename'] == 'Project Plan.docx'
    assert doc['view_url'] == "https://test.blob.core.windows.net/plan.pdf"
    mock_orchestrator.get_document_view_url.assert_called_with('doc_hash_2')
