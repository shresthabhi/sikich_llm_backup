"""Tests for inline-citation source attribution in QueryService."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core.services.query_service import QueryService


def _doc(filename: str, page=1, content: str = "chunk text", file_hash: str = "h"):
    return SimpleNamespace(
        page_content=content,
        metadata={
            "original_filename": filename,
            "page": page,
            "file_hash": file_hash,
        },
    )


def test_format_numbered_context_assigns_sequential_indices():
    docs = [
        _doc("a.pdf", page=3, content="alpha"),
        _doc("b.pdf", page=None, content="beta"),
        _doc("c.docx", page=7, content="gamma"),
    ]
    ctx = QueryService._format_numbered_context(docs)
    assert "[Source 1] (a.pdf, p.3)" in ctx
    assert "[Source 2] (b.pdf)" in ctx
    assert "[Source 3] (c.docx, p.7)" in ctx
    # Body content is preserved
    assert "alpha" in ctx and "beta" in ctx and "gamma" in ctx


def test_extract_cited_indices_basic():
    text = "Revenue was $5M [1][3]. Costs were $2M [2]."
    assert QueryService._extract_cited_indices(text, max_index=3) == [1, 2, 3]


def test_extract_cited_indices_drops_out_of_range():
    text = "First [1] then [9] then [0] then [2]."
    # 0 is invalid (1-based); 9 exceeds max_index=2
    assert QueryService._extract_cited_indices(text, max_index=2) == [1, 2]


def test_extract_cited_indices_dedupes_and_sorts():
    text = "[3][1][2][1][3][3]"
    assert QueryService._extract_cited_indices(text, max_index=3) == [1, 2, 3]


def test_extract_cited_indices_empty_when_no_markers():
    assert QueryService._extract_cited_indices("plain answer with no citations", max_index=5) == []


def test_extract_cited_indices_empty_with_zero_sources():
    assert QueryService._extract_cited_indices("Has [1] markers but no sources", max_index=0) == []


def test_extract_cited_indices_ignores_brackets_without_digits():
    text = "Some [TODO] and [N/A] and [filename.pdf] but no real [N]"
    assert QueryService._extract_cited_indices(text, max_index=5) == []


@pytest.fixture
def query_service(mock_env_vars):
    """Build a QueryService with all dependencies mocked."""
    svc = QueryService(
        vector_store=MagicMock(),
        llm_provider=MagicMock(),
        metadata_repo=MagicMock(),
        blob_repo=MagicMock(),
        advanced_retriever=None,
    )
    return svc


def test_build_sources_adds_source_index(query_service):
    docs = [
        _doc("first.pdf", page=1, file_hash="h1"),
        _doc("second.pdf", page=2, file_hash="h2"),
    ]
    # suppress_links=True so we don't try to generate SAS URLs in the test
    sources = query_service._build_sources(docs, suppress_links=True)
    assert [s["source_index"] for s in sources] == [1, 2]
    assert sources[0]["filename"] == "first.pdf"
    assert sources[1]["filename"] == "second.pdf"


def test_ask_returns_three_tuple_with_cited_indices(query_service):
    """ask() must return (answer, sources, cited_indices) — 3-tuple, not 2."""
    docs = [
        _doc("a.pdf", page=1, content="alpha", file_hash="ha"),
        _doc("b.pdf", page=2, content="beta", file_hash="hb"),
    ]
    query_service._retrieve = MagicMock(return_value=docs)
    # Bypass SAS URL generation (no real blob client in tests)
    query_service.get_document_view_url = MagicMock(return_value=None)

    fake_llm = MagicMock()
    fake_llm.invoke = MagicMock(
        return_value=SimpleNamespace(content="Revenue was $5M [1] and grew [2].")
    )
    query_service.llm_provider.get_llm = MagicMock(return_value=fake_llm)

    answer, sources, cited = query_service.ask("test query", anonymized_only=False)
    assert "[1]" in answer and "[2]" in answer
    assert len(sources) == 2
    assert cited == [1, 2]


def test_ask_anonymized_returns_empty_sources_and_no_citations(query_service):
    """Anonymized mode must suppress both sources AND cited_indices."""
    query_service._retrieve = MagicMock(return_value=[])
    answer, sources, cited = query_service.ask("test", anonymized_only=True)
    assert sources == []
    assert cited == []
    # No-data branch returns the NO_ANON_DATA_MSG without calling the LLM
    assert sources == [] and cited == []


def test_ask_does_not_cite_indices_beyond_retrieved_count(query_service):
    """If LLM hallucinates [99], it must be dropped from cited_indices."""
    docs = [_doc("only.pdf", file_hash="h1")]
    query_service._retrieve = MagicMock(return_value=docs)
    query_service.get_document_view_url = MagicMock(return_value=None)

    fake_llm = MagicMock()
    fake_llm.invoke = MagicMock(
        return_value=SimpleNamespace(content="Claim [1] and false [99].")
    )
    query_service.llm_provider.get_llm = MagicMock(return_value=fake_llm)

    _answer, sources, cited = query_service.ask("test", anonymized_only=False)
    assert len(sources) == 1
    assert cited == [1]  # [99] dropped — out of range


# ----- Multi-cite parser -----

def test_multi_cite_comma_list():
    assert QueryService._extract_cited_indices("Claim [1,2,3].", max_index=5) == [1, 2, 3]


def test_multi_cite_comma_list_with_spaces():
    assert QueryService._extract_cited_indices("Claim [1, 2, 3].", max_index=5) == [1, 2, 3]


def test_multi_cite_dash_range():
    assert QueryService._extract_cited_indices("Claim [1-4].", max_index=5) == [1, 2, 3, 4]


def test_multi_cite_semicolon_list():
    assert QueryService._extract_cited_indices("Claim [1; 2; 3].", max_index=5) == [1, 2, 3]


def test_multi_cite_mixed_styles():
    text = "First [1] then [2,3] then [4-5]."
    assert QueryService._extract_cited_indices(text, max_index=5) == [1, 2, 3, 4, 5]


def test_multi_cite_filters_out_of_range_in_list():
    text = "Claim [1, 99, 2]."
    assert QueryService._extract_cited_indices(text, max_index=3) == [1, 2]


# ----- Claims-engine fallback -----

def test_claims_engine_skips_when_answer_short(query_service):
    """Short answers don't trigger retro-cite — would feel like wasted latency."""
    out, cited = query_service._retro_cite(
        "Short answer.",
        [_doc("a.pdf", file_hash="h1"), _doc("b.pdf", file_hash="h2")],
        [
            {"filename": "a.pdf", "file_hash": "h1", "source_index": 1, "snippet": ""},
            {"filename": "b.pdf", "file_hash": "h2", "source_index": 2, "snippet": ""},
        ],
    )
    assert cited == []
    assert out == "Short answer."


def test_claims_engine_skips_when_too_few_sources(query_service):
    """One source isn't worth a retro-cite call."""
    long_answer = "This is a long enough answer to exceed the minimum length threshold for retro-cite. " * 2
    out, cited = query_service._retro_cite(
        long_answer,
        [_doc("a.pdf", file_hash="h1")],
        [{"filename": "a.pdf", "file_hash": "h1", "source_index": 1, "snippet": ""}],
    )
    assert cited == []
    assert out == long_answer


def test_claims_engine_invokes_fast_model_and_returns_markers(query_service):
    """When the primary answer has no citations and conditions are met, the fast
    model is called and its output is parsed for [N] markers."""
    long_answer = "Revenue grew sharply last quarter. Operating costs declined. " * 2

    fast_llm = MagicMock()
    fast_llm.invoke = MagicMock(
        return_value=SimpleNamespace(
            content="Revenue grew sharply last quarter [1]. Operating costs declined [2]."
        )
    )
    query_service.llm_provider.get_llm = MagicMock(return_value=fast_llm)

    docs = [_doc("a.pdf", file_hash="h1"), _doc("b.pdf", file_hash="h2")]
    sources = [
        {"filename": "a.pdf", "file_hash": "h1", "source_index": 1, "snippet": ""},
        {"filename": "b.pdf", "file_hash": "h2", "source_index": 2, "snippet": ""},
    ]
    out, cited = query_service._retro_cite(long_answer, docs, sources)
    assert cited == [1, 2]
    assert "[1]" in out and "[2]" in out
    fast_llm.invoke.assert_called_once()


def test_claims_engine_falls_back_silently_on_error(query_service):
    """If the retro LLM call throws, return the original answer with empty cited."""
    long_answer = "Lorem ipsum dolor sit amet consectetur adipiscing elit, sed do eiusmod tempor."

    bad_llm = MagicMock()
    bad_llm.invoke = MagicMock(side_effect=RuntimeError("model unavailable"))
    query_service.llm_provider.get_llm = MagicMock(return_value=bad_llm)

    docs = [_doc("a.pdf", file_hash="h1"), _doc("b.pdf", file_hash="h2")]
    sources = [
        {"filename": "a.pdf", "file_hash": "h1", "source_index": 1, "snippet": ""},
        {"filename": "b.pdf", "file_hash": "h2", "source_index": 2, "snippet": ""},
    ]
    out, cited = query_service._retro_cite(long_answer, docs, sources)
    assert cited == []
    assert out == long_answer


def test_ask_triggers_claims_engine_when_primary_skips_citations(query_service):
    """End-to-end: primary LLM answers without citations -> retro-cite kicks in."""
    docs = [
        _doc("a.pdf", page=1, content="alpha", file_hash="h1"),
        _doc("b.pdf", page=2, content="beta", file_hash="h2"),
    ]
    query_service._retrieve = MagicMock(return_value=docs)
    query_service.get_document_view_url = MagicMock(return_value=None)

    primary_response = SimpleNamespace(
        content=(
            "Revenue grew sharply last quarter and operating costs declined. "
            "Margins expanded notably and free cash flow improved year over year."
        )
    )
    retro_response = SimpleNamespace(
        content=(
            "Revenue grew sharply last quarter [1] and operating costs declined [2]. "
            "Margins expanded notably [1,2] and free cash flow improved year over year [1]."
        )
    )

    smart_llm = MagicMock()
    smart_llm.invoke = MagicMock(return_value=primary_response)
    fast_llm = MagicMock()
    fast_llm.invoke = MagicMock(return_value=retro_response)

    def get_llm(name: str):
        return smart_llm if name == "smart" else fast_llm

    query_service.llm_provider.get_llm = MagicMock(side_effect=get_llm)

    answer, sources, cited = query_service.ask("test", anonymized_only=False)
    assert cited == [1, 2]
    assert "[1]" in answer and "[2]" in answer
    fast_llm.invoke.assert_called_once()


# ----- Filename multi-cite (agent path normalization) -----

def test_normalize_supports_comma_filename_list():
    from core.agent.agent_executor import _normalize_citations
    answer = "Combined claim [a.pdf, b.pdf]."
    sources = [
        {"filename": "a.pdf", "file_hash": "h1", "source_index": 1},
        {"filename": "b.pdf", "file_hash": "h2", "source_index": 2},
    ]
    out, cited = _normalize_citations(answer, sources)
    assert "[1,2]" in out
    assert cited == [1, 2]


def test_normalize_passes_numeric_bodies_through():
    from core.agent.agent_executor import _normalize_citations
    answer = "Direct numeric [1, 2] alongside filename [c.pdf]."
    sources = [
        {"filename": "a.pdf", "file_hash": "h1", "source_index": 1},
        {"filename": "b.pdf", "file_hash": "h2", "source_index": 2},
        {"filename": "c.pdf", "file_hash": "h3", "source_index": 3},
    ]
    out, cited = _normalize_citations(answer, sources)
    assert "[1, 2]" in out  # numeric body untouched
    assert "[3]" in out  # c.pdf rewritten
    assert cited == [1, 2, 3]
