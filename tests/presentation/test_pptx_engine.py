"""Regression tests for PptxEngine targeted at the three known bugs.

These tests don't hit the backend or the LLM — they construct a tiny synthetic
template via tests/presentation/fixtures/make_synthetic_template.py and call
PptxEngine directly with hand-crafted slide_contents dicts (emulating what the
LLM would produce).
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pytest
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from core.presentation.pptx_engine import PptxEngine
from tests.presentation.fixtures.make_synthetic_template import build_synthetic_template


# ── Helpers ──────────────────────────────────────────────────────────

def _walk(shapes) -> Iterable[tuple[str, str, str | None]]:
    """Yield (shape_name, text, table_cells_as_str_or_None) recursing into groups."""
    for s in shapes:
        if s.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _walk(s.shapes)
            continue
        text = s.text_frame.text if s.has_text_frame else ""
        tbl = None
        if s.has_table:
            tbl = " | ".join(
                ",".join(c.text_frame.text.strip() for c in row.cells)
                for row in s.table.rows
            )
        yield (s.name, text, tbl)


def _all_text(pptx_path: Path) -> str:
    """Concatenate every piece of text in the deck into a single blob for fuzzy checks."""
    prs = Presentation(str(pptx_path))
    parts: list[str] = []
    for slide in prs.slides:
        for name, text, tbl in _walk(slide.shapes):
            if text:
                parts.append(text)
            if tbl:
                parts.append(tbl)
    return "\n".join(parts)


@pytest.fixture
def synthetic_template(tmp_path: Path) -> Path:
    return build_synthetic_template(tmp_path / "synth.pptx")


# ── Issue 1 — group-child clearing ───────────────────────────────────

def test_group_children_cleared_when_group_targeted_for_partial_replace(
    synthetic_template: Path, tmp_path: Path,
):
    """
    The LLM targets ONE child inside Group 24 via a shape_path modification. The
    OTHER two children of the group must be cleared — they must NOT keep their
    template sample text.

    Before the fix: the clearing loop does `continue` on Group 24 because it's in
    `targeted_shapes`, so Activity 2 and Activity 3 retain "Sample activity TWO"
    and "Sample activity THREE".
    """
    out = tmp_path / "out.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": []},  # slide 0 — don't touch
        {"modifications": [
            # Only ONE child of the group is targeted — by path
            {"action": "replace_nested_text",
             "shape_path": "Group 24 > Activity 1",
             "new_text": "Real new activity 1"},
            # Also rewrite the sibling top-level title so it isn't flagged as leftover
            {"action": "replace_text", "shape_name": "SlideTitle",
             "new_text": "New title"},
        ]},
        {"modifications": []},  # slide 2 — don't touch
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))

    blob = _all_text(out)
    assert "Real new activity 1" in blob, "targeted child was not replaced"
    assert "Sample activity TWO" not in blob, \
        "Activity 2 still has template sample text — group children not cleared"
    assert "Sample activity THREE" not in blob, \
        "Activity 3 still has template sample text — group children not cleared"


def test_group_children_cleared_when_group_not_targeted_at_all(
    synthetic_template: Path, tmp_path: Path,
):
    """
    LLM doesn't target Group 24 or any of its children. All three children
    should be cleared (no leftover 'Sample activity …' strings).
    """
    out = tmp_path / "out2.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": []},
        {"modifications": [
            {"action": "replace_text", "shape_name": "SlideTitle",
             "new_text": "New title only"},
        ]},
        {"modifications": []},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))

    blob = _all_text(out)
    assert "Sample activity ONE" not in blob
    assert "Sample activity TWO" not in blob
    assert "Sample activity THREE" not in blob


def test_set_group_items_on_targeted_group_populates_children(
    synthetic_template: Path, tmp_path: Path,
):
    """
    Regression: the recursive-clearer fix must NOT pre-clear group children
    when the LLM targets the group with set_group_items — that action reads
    existing child text to decide where to write, so pre-clearing leaves it
    with empty text_children and the items never land.
    """
    out = tmp_path / "out_sgi.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": []},
        {"modifications": [
            {"action": "set_group_items", "shape_name": "Group 24",
             "items": ["Real A", "Real B", "Real C"]},
            {"action": "replace_text", "shape_name": "SlideTitle",
             "new_text": "TitleX"},
        ]},
        {"modifications": []},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))
    blob = _all_text(out)
    assert "Real A" in blob
    assert "Real B" in blob
    assert "Real C" in blob
    assert "Sample activity ONE" not in blob
    assert "Sample activity TWO" not in blob
    assert "Sample activity THREE" not in blob


def test_replace_text_accepts_path_style_shape_name(
    synthetic_template: Path, tmp_path: Path,
):
    """
    Regression: the LLM sometimes puts a full path (e.g.
    'Group 24 > Group 1 > TextBox 23') into the `shape_name` field with
    `action: "replace_text"` instead of using `action: "replace_nested_text"`
    + `shape_path`. The engine must still locate the nested leaf; otherwise
    _find_shape returns None, the modification is silently skipped, and the
    template sample text survives.
    """
    out = tmp_path / "out_path.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": []},
        {"modifications": [
            # Path-as-shape_name style (the real-world LLM output)
            {"action": "replace_text",
             "shape_name": "Group 24 > Activity 1",
             "new_text": "LANDED-A"},
            {"action": "replace_text",
             "shape_name": "Group 24 > Activity 2",
             "new_text": "LANDED-B"},
            {"action": "replace_text",
             "shape_name": "Group 24 > Activity 3",
             "new_text": "LANDED-C"},
            {"action": "replace_text",
             "shape_name": "SlideTitle",
             "new_text": "T"},
        ]},
        {"modifications": []},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))
    blob = _all_text(out)
    assert "LANDED-A" in blob
    assert "LANDED-B" in blob
    assert "LANDED-C" in blob
    assert "Sample activity ONE" not in blob
    assert "Sample activity TWO" not in blob
    assert "Sample activity THREE" not in blob


def test_find_shape_recurses_into_groups(synthetic_template: Path, tmp_path: Path):
    """
    When the LLM targets a deeply-nested shape by bare `shape_name` (no
    shape_path), _find_shape should locate it inside the group.
    """
    out = tmp_path / "out3.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": []},
        {"modifications": [
            # Note: using shape_name (not shape_path) for a nested shape
            {"action": "replace_text", "shape_name": "Activity 2",
             "new_text": "Activity-2-was-found"},
        ]},
        {"modifications": []},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))
    blob = _all_text(out)
    assert "Activity-2-was-found" in blob, \
        "_find_shape did not recurse into Group 24 to find 'Activity 2'"



def test_bullet_list_strips_leading_dashes(
    synthetic_template: Path, tmp_path: Path,
):
    """
    The template supplies its own bullet glyph. When the LLM sends items
    starting with '- ' / '• ' / '* ', the engine must strip those before
    placing so the rendered slide doesn't get a double-bullet ("• - Foo").
    """
    out = tmp_path / "out_bullets.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": [
            {"action": "set_bullet_list", "shape_name": "Title",
             "items": [
                 "- Alpha",
                 "• Beta",
                 "* Gamma",
                 "  - Indented Delta",
                 "1. Epsilon",  # not stripped (not a numbered list)
             ]},
        ]},
        {"modifications": []},
        {"modifications": []},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))

    prs = Presentation(str(out))
    title_shape = next(s for s in prs.slides[0].shapes if s.name == "Title")
    texts = [p.text.strip() for p in title_shape.text_frame.paragraphs]
    # Sanitized: no leading dash/dot/bullet markers
    assert "Alpha" in texts
    assert "Beta" in texts
    assert "Gamma" in texts
    assert "Indented Delta" in texts
    # 1. is a numeric prefix and since this is NOT a numbered list, we
    # conservatively keep it.
    assert any("1. Epsilon" == t or "Epsilon" == t for t in texts)
    # Ensure no leading dash survived
    for t in texts:
        assert not t.startswith("- ")
        assert not t.startswith("• ")
        assert not t.startswith("* ")


def test_numbered_list_strips_leading_numeric_prefix(
    synthetic_template: Path, tmp_path: Path,
):
    """Numbered lists should strip '1. ', '2) ' prefixes — the template owns the
    <a:buAutoNum> marker."""
    out = tmp_path / "out_num.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": [
            {"action": "set_numbered_list", "shape_name": "Title",
             "items": ["1. First", "2) Second", "Third"]},
        ]},
        {"modifications": []},
        {"modifications": []},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))
    prs = Presentation(str(out))
    title_shape = next(s for s in prs.slides[0].shapes if s.name == "Title")
    texts = [p.text.strip() for p in title_shape.text_frame.paragraphs]
    assert "First" in texts
    assert "Second" in texts
    assert "Third" in texts
    for t in texts:
        assert not t.startswith(("1.", "2)", "-"))


def test_replace_text_strips_per_line_dashes(
    synthetic_template: Path, tmp_path: Path,
):
    """
    When the LLM sends multi-line replace_text like 'Heading:\\n- line1\\n- line2',
    each bulleted line should arrive without the leading dash. The template's
    existing bullet formatting applies instead.
    """
    out = tmp_path / "out_multiline.pptx"
    engine = PptxEngine()
    multi = "Overview:\n- Bullet one\n- Bullet two\n  - Nested item"
    contents = [
        {"modifications": [
            {"action": "replace_text", "shape_name": "Title",
             "new_text": multi},
        ]},
        {"modifications": []},
        {"modifications": []},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))
    prs = Presentation(str(out))
    title_shape = next(s for s in prs.slides[0].shapes if s.name == "Title")
    all_text = title_shape.text_frame.text
    assert "Bullet one" in all_text
    assert "Bullet two" in all_text
    assert "Nested item" in all_text
    # No lines should begin with a dash
    for line in all_text.split("\n"):
        assert not line.strip().startswith("- ")


