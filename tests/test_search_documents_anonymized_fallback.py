from langchain_core.documents import Document
from unittest.mock import MagicMock


def test_search_documents_redacts_when_redaction_map_build_fails(mock_orchestrator, monkeypatch):
    from core.agent.tools import (
        bind_invocation_to_thread,
        search_documents,
        set_anonymized_mode,
        set_orchestrator,
    )
    import core.agent.agent_executor as agent_executor

    set_orchestrator(mock_orchestrator)
    mock_orchestrator.advanced_retriever = MagicMock()
    mock_orchestrator.advanced_retriever.retrieve.return_value = [
        Document(
            page_content="Client John Doe contact john.doe@example.com",
            metadata={"original_filename": "acme_client_contract.pdf", "page": 1, "file_hash": "abc123"},
        )
    ]

    def _raise_map_build(*args, **kwargs):
        raise RuntimeError("map build failed")

    monkeypatch.setattr(agent_executor, "_build_redaction_map", _raise_map_build)

    invocation_id = "test-anon-redaction-fallback"
    set_anonymized_mode(True, invocation_id)
    bind_invocation_to_thread(invocation_id)
    try:
        result = search_documents.func("client details", k=1)
    finally:
        set_anonymized_mode(False, invocation_id)

    assert result["count"] == 1
    assert result["results"][0]["filename"] == "[REDACTED]"
    assert result["results"][0]["content"] == "[REDACTED]"
