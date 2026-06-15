"""Tests for the agent's [filename] -> [N] citation normalizer."""

from core.agent.agent_executor import _normalize_citations


def _sources(*names):
    return [
        {"filename": name, "file_hash": f"h{i}", "source_index": i}
        for i, name in enumerate(names, start=1)
    ]


def test_normalize_replaces_filename_with_index():
    answer = "Revenue was $5M [acme.pdf] and grew Q3 [report.docx]."
    srcs = _sources("acme.pdf", "report.docx")
    out, cited = _normalize_citations(answer, srcs)
    assert "[1]" in out and "[2]" in out
    assert "[acme.pdf]" not in out
    assert cited == [1, 2]


def test_normalize_handles_multiple_filename_citations_in_a_row():
    answer = "Combined claim [a.pdf][b.pdf]."
    srcs = _sources("a.pdf", "b.pdf")
    out, cited = _normalize_citations(answer, srcs)
    assert "[1][2]" in out
    assert cited == [1, 2]


def test_normalize_leaves_unknown_filenames_alone():
    answer = "Known [a.pdf] but unknown [ghost.pdf]."
    srcs = _sources("a.pdf")
    out, cited = _normalize_citations(answer, srcs)
    assert "[1]" in out
    assert "[ghost.pdf]" in out  # untouched — LLM hallucinated
    assert cited == [1]


def test_normalize_handles_already_numeric_markers():
    """If the agent emits [1] directly, parser should still derive cited_indices."""
    answer = "Already numeric [1] and [2]."
    srcs = _sources("a.pdf", "b.pdf")
    out, cited = _normalize_citations(answer, srcs)
    assert out == answer  # nothing to replace
    assert cited == [1, 2]


def test_normalize_dedupes_repeated_citations():
    answer = "[1][1] then [2] then [1]."
    srcs = _sources("a.pdf", "b.pdf")
    _out, cited = _normalize_citations(answer, srcs)
    assert cited == [1, 2]


def test_normalize_drops_out_of_range_indices():
    answer = "Valid [1] then invalid [5]."
    srcs = _sources("a.pdf")  # only 1 source
    _out, cited = _normalize_citations(answer, srcs)
    assert cited == [1]


def test_normalize_returns_empty_when_no_sources():
    answer = "Has [1] markers"
    out, cited = _normalize_citations(answer, [])
    assert out == answer
    assert cited == []


def test_normalize_returns_empty_when_no_answer():
    out, cited = _normalize_citations("", _sources("a.pdf"))
    assert out == ""
    assert cited == []


def test_normalize_prefers_longest_filename_first():
    """Avoid partial-match collisions: 'report.pdf' shouldn't be eaten by 'report'."""
    answer = "Cite [annual_report.pdf] not [report.pdf]."
    srcs = [
        {"filename": "report.pdf", "file_hash": "h1", "source_index": 1},
        {"filename": "annual_report.pdf", "file_hash": "h2", "source_index": 2},
    ]
    out, cited = _normalize_citations(answer, srcs)
    assert "[2]" in out  # annual_report.pdf
    assert "[1]" in out  # report.pdf
    assert sorted(cited) == [1, 2]
