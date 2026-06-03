"""Regression tests for TemplateService chat-fill (interpret_message) and the
output-sanitization guardrails added for defect S.I 38 (LegalTech / Archive
templates repeating Record Type / Record Count with the same info).
"""

import json
from unittest.mock import MagicMock

import pytest

from core.services.template_service import TemplateService


class FakeLLM:
    """Minimal stand-in for AzureChatOpenAI: returns queued .content strings."""

    def __init__(self, replies):
        self._replies = list(replies)
        self.calls = 0
        self.last_prompt = ""

    def invoke(self, prompt):
        self.calls += 1
        self.last_prompt = prompt
        reply = self._replies.pop(0)
        return MagicMock(content=reply)


def _service(smart_llm, fast_llm=None, schema=None):
    repo = MagicMock()
    repo.get.return_value = {
        "name": "LegalTech Managed Services SOW",
        "description": "test",
        "variables_schema": schema or [],
    }
    return TemplateService(
        template_repo=repo,
        analyzer=MagicMock(),
        blob_repo=MagicMock(),
        llm=smart_llm,
        fast_llm=fast_llm or MagicMock(),
    )


# ----------------------------------------------------------------------
# _sanitize_table_value (pure)
# ----------------------------------------------------------------------

def test_sanitize_table_dedupes_repeated_rows():
    val = {"headers": ["Record Type", "Record Count"],
           "rows": [["Matter", "10"], ["Matter", "10"], ["Document", "5"]]}
    out = TemplateService._sanitize_table_value(val)
    assert out["rows"] == [["Matter", "10"], ["Document", "5"]]


def test_sanitize_table_drops_empty_rows():
    val = {"headers": ["A", "B"], "rows": [["", ""], ["x", "y"]]}
    out = TemplateService._sanitize_table_value(val)
    assert out["rows"] == [["x", "y"]]


def test_sanitize_table_rejects_malformed():
    assert TemplateService._sanitize_table_value("not a dict") is None
    assert TemplateService._sanitize_table_value({"headers": "x", "rows": []}) is None


# ----------------------------------------------------------------------
# interpret_message
# ----------------------------------------------------------------------

SCHEMA = [
    {"variable_id": "record_type", "display_name": "Record Type", "type": "string",
     "required": True, "description": "Type of record"},
    {"variable_id": "record_count", "display_name": "Record Count", "type": "string",
     "required": True, "description": "Number of records"},
]


def test_uses_smart_model_not_fast():
    smart = FakeLLM([json.dumps({"response": "ok", "updated_variables": {}, "newly_filled": []})])
    fast = MagicMock()
    svc = _service(smart, fast_llm=fast, schema=SCHEMA)
    svc.interpret_message("t1", "hi", {}, [])
    assert smart.calls == 1
    fast.invoke.assert_not_called()


def test_duplicate_value_across_fields_warns():
    # The exact defect: same value lands in two distinct variables.
    reply = json.dumps({
        "response": "Filled both fields.",
        "updated_variables": {"record_type": "Matter Records", "record_count": "Matter Records"},
        "newly_filled": ["record_type", "record_count"],
    })
    svc = _service(FakeLLM([reply]), schema=SCHEMA)
    out = svc.interpret_message("t1", "...", {}, [])
    # Both kept (per spec: keep both, warn).
    assert out["updated_variables"]["record_type"] == "Matter Records"
    assert out["updated_variables"]["record_count"] == "Matter Records"
    # Warning surfaced naming both fields.
    assert "Record Type" in out["response"] and "Record Count" in out["response"]
    assert "same value" in out["response"]


def test_drops_unknown_variable_ids():
    reply = json.dumps({
        "response": "ok",
        "updated_variables": {"record_type": "Matter", "bogus_field": "junk"},
        "newly_filled": ["record_type", "bogus_field"],
    })
    svc = _service(FakeLLM([reply]), schema=SCHEMA)
    out = svc.interpret_message("t1", "...", {}, [])
    assert "bogus_field" not in out["updated_variables"]
    assert out["updated_variables"]["record_type"] == "Matter"
    assert "bogus_field" not in out["newly_filled"]


def test_retries_on_malformed_json_then_succeeds():
    good = json.dumps({"response": "ok", "updated_variables": {"record_type": "Matter"},
                       "newly_filled": ["record_type"]})
    svc = _service(FakeLLM(["this is not json", good]), schema=SCHEMA)
    out = svc.interpret_message("t1", "paste everything", {}, [])
    assert out["updated_variables"]["record_type"] == "Matter"


def test_graceful_message_when_both_attempts_fail():
    svc = _service(FakeLLM(["nope", "still nope"]), schema=SCHEMA)
    out = svc.interpret_message("t1", "garbled", {}, [])
    assert out["updated_variables"] == {}
    assert "one at a time" in out["response"].lower()


# ----------------------------------------------------------------------
# Strict-extraction prompt rules (number-word + ordered row fill)
# ----------------------------------------------------------------------

def test_prompt_includes_number_word_and_ordered_row_rules():
    smart = FakeLLM([json.dumps({"response": "ok", "updated_variables": {}, "newly_filled": []})])
    svc = _service(smart, schema=SCHEMA)
    svc.interpret_message("t1", "record types are 30, 50, 60", {}, [])
    assert "NUMBER-WORD NORMALIZATION" in smart.last_prompt
    assert "ORDERED ROW FILL" in smart.last_prompt


# ----------------------------------------------------------------------
# Chat-overwrite conflict detection (Layer 3.5)
# ----------------------------------------------------------------------

def test_conflict_when_chat_overwrites_filled_with_different_value():
    reply = json.dumps({
        "response": "Updated record type.",
        "updated_variables": {"record_type": "Document"},
        "newly_filled": ["record_type"],
    })
    svc = _service(FakeLLM([reply]), schema=SCHEMA)
    out = svc.interpret_message("t1", "make it Document", {"record_type": "Matter"}, [])
    # Conflict surfaced — NOT auto-applied; old value retained.
    assert len(out["conflicts"]) == 1
    c = out["conflicts"][0]
    assert c["variable_id"] == "record_type"
    assert c["old_value"] == "Matter"
    assert c["new_value"] == "Document"
    assert out["updated_variables"]["record_type"] == "Matter"
    assert "record_type" not in out["newly_filled"]


def test_no_conflict_when_value_unchanged():
    reply = json.dumps({
        "response": "ok",
        "updated_variables": {"record_type": "Matter"},
        "newly_filled": [],
    })
    svc = _service(FakeLLM([reply]), schema=SCHEMA)
    out = svc.interpret_message("t1", "Matter again", {"record_type": "Matter"}, [])
    assert out["conflicts"] == []
    assert out["updated_variables"]["record_type"] == "Matter"


def test_new_value_applies_without_conflict():
    reply = json.dumps({
        "response": "ok",
        "updated_variables": {"record_count": "5"},
        "newly_filled": ["record_count"],
    })
    svc = _service(FakeLLM([reply]), schema=SCHEMA)
    out = svc.interpret_message("t1", "5 records", {"record_type": "Matter"}, [])
    assert out["conflicts"] == []
    assert out["updated_variables"]["record_count"] == "5"
    assert out["updated_variables"]["record_type"] == "Matter"  # carried forward
    assert "record_count" in out["newly_filled"]


# ----------------------------------------------------------------------
# Table value round-trip through interpret_message
# ----------------------------------------------------------------------

TABLE_SCHEMA = [
    {"variable_id": "record_types", "display_name": "Record Types", "type": "table",
     "required": True, "description": "Record types to migrate",
     "table_columns": ["Record Type"]},
]


def test_table_value_round_trips_as_headers_rows():
    reply = json.dumps({
        "response": "Added record types.",
        "updated_variables": {
            "record_types": {"headers": ["Record Type"], "rows": [["30"], ["50"], ["60"]]}
        },
        "newly_filled": ["record_types"],
    })
    svc = _service(FakeLLM([reply]), schema=TABLE_SCHEMA)
    out = svc.interpret_message("t1", "record types 30, 50, 60", {}, [])
    tv = out["updated_variables"]["record_types"]
    assert tv["headers"] == ["Record Type"]
    assert tv["rows"] == [["30"], ["50"], ["60"]]  # order preserved, no padding


# ----------------------------------------------------------------------
# Shared fill pipeline — preview == download by construction
# ----------------------------------------------------------------------

from docx import Document


RENDER_SCHEMA = [
    {"variable_id": "company", "display_name": "Company Name", "type": "string"},
    {"variable_id": "product", "display_name": "Product", "type": "string"},
]
RENDER_PMAP = {"company": ["Company Name"], "product": ["Product"]}


def test_render_fills_scalar_and_leaves_unfilled_placeholder():
    svc = _service(MagicMock())
    doc = Document()
    doc.add_paragraph("Company: {{Company Name}}")
    doc.add_paragraph("Product: {{Product}}")
    svc._render_filled_document(doc, {"company": "Acme"}, RENDER_SCHEMA, RENDER_PMAP)
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Acme" in text
    assert "{{Company Name}}" not in text
    assert "{{Product}}" in text  # unfilled placeholder survives for partial generation


def test_preview_and_download_share_one_fill_pipeline():
    # Both get_template_preview and generate_from_template call
    # _render_filled_document — same inputs must produce identical filled text,
    # which is what makes the preview WYSIWYG with the downloaded doc.
    svc = _service(MagicMock())
    variables = {"company": "Acme Corp", "product": "Vault"}

    def render() -> str:
        d = Document()
        d.add_paragraph("Client: {{Company Name}} — Product: {{Product}}")
        svc._render_filled_document(d, variables, RENDER_SCHEMA, RENDER_PMAP)
        return "\n".join(p.text for p in d.paragraphs)

    first = render()
    assert first == render()
    assert "Acme Corp" in first and "Vault" in first


def test_build_replacement_map_passes_table_value_through():
    svc = _service(MagicMock())
    tv = {"headers": ["Record Type"], "rows": [["30"], ["50"]]}
    out = svc._build_replacement_map(
        {"record_types": tv}, TABLE_SCHEMA, {"record_types": ["Record Types"]}
    )
    assert out["{{Record Types}}"] == tv


# ----------------------------------------------------------------------
# In-cell table fill — placeholders embedded inside a static Word table
# (Archive "Record Types | Record Count" pattern). One placeholder per data
# row; fill positionally with dynamic row growth/shrink.
# ----------------------------------------------------------------------

INTABLE_SCHEMA = [
    {"variable_id": "record_types", "display_name": "Record Types", "type": "table",
     "table_columns": ["Record Types"]},
    {"variable_id": "record_count", "display_name": "Record Count", "type": "table",
     "table_columns": ["Record Count"]},
]
INTABLE_PMAP = {
    "record_types": ["Record Types"],
    "record_count": ["Record Count"],
}


def _intable_doc(data_rows: int = 3):
    """Build a doc with a static 2-col table: header + N placeholder rows,
    each row holding {{Record Types}} | {{Record Count}}."""
    d = Document()
    tbl = d.add_table(rows=1 + data_rows, cols=2)
    tbl.rows[0].cells[0].text = "Record Types"
    tbl.rows[0].cells[1].text = "Record Count"
    for i in range(1, 1 + data_rows):
        tbl.rows[i].cells[0].text = "{{Record Types}}"
        tbl.rows[i].cells[1].text = "{{Record Count}}"
    return d


def _table_grid(doc):
    return [[c.text for c in row.cells] for row in doc.tables[0].rows]


def test_intable_fills_both_columns_positionally():
    svc = _service(MagicMock())
    doc = _intable_doc(3)
    variables = {
        "record_types": {"headers": ["Record Types"],
                         "rows": [["Crucial"], ["Sick Age"], ["Routine"]]},
        "record_count": {"headers": ["Record Count"],
                         "rows": [["20"], ["40"], ["10"]]},
    }
    svc._render_filled_document(doc, variables, INTABLE_SCHEMA, INTABLE_PMAP)
    assert _table_grid(doc) == [
        ["Record Types", "Record Count"],
        ["Crucial", "20"],
        ["Sick Age", "40"],
        ["Routine", "10"],
    ]


def test_intable_grows_rows_to_match_values():
    svc = _service(MagicMock())
    doc = _intable_doc(3)  # template has only 3 placeholder rows
    variables = {
        "record_types": {"headers": ["Record Types"],
                         "rows": [["A"], ["B"], ["C"], ["D"], ["E"]]},
        "record_count": {"headers": ["Record Count"],
                         "rows": [["1"], ["2"], ["3"], ["4"], ["5"]]},
    }
    svc._render_filled_document(doc, variables, INTABLE_SCHEMA, INTABLE_PMAP)
    grid = _table_grid(doc)
    assert len(grid) == 6  # header + 5
    assert grid[5] == ["E", "5"]


def test_intable_partial_keeps_unfilled_column_placeholder():
    svc = _service(MagicMock())
    doc = _intable_doc(3)
    variables = {
        "record_types": {"headers": ["Record Types"], "rows": [["X"], ["Y"]]},
    }
    svc._render_filled_document(doc, variables, INTABLE_SCHEMA, INTABLE_PMAP)
    assert _table_grid(doc) == [
        ["Record Types", "Record Count"],
        ["X", "{{Record Count}}"],
        ["Y", "{{Record Count}}"],
    ]


def test_intable_blank_leaves_all_placeholders():
    svc = _service(MagicMock())
    doc = _intable_doc(3)
    svc._render_filled_document(doc, {}, INTABLE_SCHEMA, INTABLE_PMAP)
    grid = _table_grid(doc)
    assert all(cell == "{{Record Types}}" for cell, _ in grid[1:])
    assert len(grid) == 4  # untouched
