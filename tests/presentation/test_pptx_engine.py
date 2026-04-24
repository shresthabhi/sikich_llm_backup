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


# ── Issue 2 — dynamic table column expansion ─────────────────────────

def test_set_table_strips_tableStyleId(tmp_path: Path):
    """
    Regression: PowerPoint applies the template's <a:tableStyleId> preset on
    top of our direct cell/run formatting, and the preset rules diverge from
    LibreOffice (web preview). The engine must remove tableStyleId + preset-
    routing flags (firstRow/bandRow/...) so PowerPoint renders using only
    the direct formatting we preserve — matching the preview.
    """
    from pptx import Presentation
    from pptx.util import Inches
    from lxml import etree
    NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

    src = tmp_path / "styled_tbl.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tbl_shape = slide.shapes.add_table(2, 2, Inches(1), Inches(1), Inches(6), Inches(2))
    tbl_shape.name = "T"
    # Inject a tableStyleId + preset flags into tblPr
    tblPr = tbl_shape.table._tbl.find(f"{{{NS}}}tblPr")
    tblPr.set("firstRow", "1")
    tblPr.set("bandRow", "1")
    tblPr.set("lastCol", "1")
    sid = etree.SubElement(tblPr, f"{{{NS}}}tableStyleId")
    sid.text = "{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"
    # Seed some text
    for r in range(2):
        for c in range(2):
            tbl_shape.table.cell(r, c).text = f"old-{r}{c}"
    prs.save(str(src))

    out = tmp_path / "regen.pptx"
    engine = PptxEngine()
    engine.assemble_deck(str(src), [0], [{
        "modifications": [
            {"action": "set_table_data", "shape_name": "T",
             "rows": [["H1", "H2"], ["v1", "v2"]]},
        ],
    }], str(out))

    result_prs = Presentation(str(out))
    result_tbl = next(s for s in result_prs.slides[0].shapes if s.has_table)
    tblPr = result_tbl.table._tbl.find(f"{{{NS}}}tblPr")
    assert tblPr is not None
    assert tblPr.find(f"{{{NS}}}tableStyleId") is None, \
        "tableStyleId survived — PowerPoint will apply preset on top of direct formatting"
    for attr in ("firstRow", "bandRow", "lastCol", "firstCol", "lastRow", "bandCol"):
        assert attr not in tblPr.attrib, (
            f"preset-routing attribute {attr!r} survived on tblPr"
        )


def test_set_table_skips_merged_secondary_cells(tmp_path: Path):
    """
    Regression: writing to a cell with hMerge="1" or vMerge="1" drops text
    into the hidden half of a merge. The engine must skip merged-secondary
    cells so the value provided for that slot either lands in the
    merge-origin (adjacent cell) or is silently dropped rather than written
    into the void.

    Note: if the merge is on the HEADER row, a different code path
    (_maybe_unmerge_header_row) un-merges first — that's tested separately.
    Here we put the merge on a BODY row to exercise the skip logic.
    """
    from pptx import Presentation
    from pptx.util import Inches
    NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

    src = tmp_path / "merged_body.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tbl_shape = slide.shapes.add_table(3, 3, Inches(1), Inches(1), Inches(8), Inches(3))
    tbl_shape.name = "T"
    # Merge is on BODY row 1 (col 1 gridSpan=2; col 2 hMerge=1)
    row1 = tbl_shape.table._tbl.findall(f"{{{NS}}}tr")[1]
    tcs = row1.findall(f"{{{NS}}}tc")
    tcs[1].set("gridSpan", "2")
    tcs[2].set("hMerge", "1")
    for r in range(3):
        for c in range(3):
            tbl_shape.table.cell(r, c).text = f"orig-{r}{c}"
    prs.save(str(src))

    out = tmp_path / "regen_body_merged.pptx"
    engine = PptxEngine()
    engine.assemble_deck(str(src), [0], [{
        "modifications": [
            {"action": "set_table_data", "shape_name": "T",
             "rows": [
                 ["H0", "H1", "H2"],
                 # Body-row 1 is merged in the template; LLM still sends 3
                 # values. Col 2's value must NOT land in the hidden cell.
                 ["b1c0", "b1-merge-origin", "SHOULD-NOT-LAND"],
                 ["b2c0", "b2c1", "b2c2"],
             ]},
        ],
    }], str(out))

    result_prs = Presentation(str(out))
    result_tbl = next(s for s in result_prs.slides[0].shapes if s.has_table)
    # Header row: no merges — landed normally
    assert result_tbl.table.cell(0, 0).text == "H0"
    assert result_tbl.table.cell(0, 1).text == "H1"
    assert result_tbl.table.cell(0, 2).text == "H2"
    # Body row 1: merge-origin cell got the value
    assert result_tbl.table.cell(1, 0).text == "b1c0"
    assert result_tbl.table.cell(1, 1).text == "b1-merge-origin"
    # (1,2) is hMerge secondary — SHOULD-NOT-LAND must not be written there
    assert "SHOULD-NOT-LAND" not in result_tbl.table.cell(1, 2).text, (
        "engine wrote to a merge-secondary body cell; text is invisible "
        "in every renderer"
    )
    # Body row 2 (no merge): normal
    assert result_tbl.table.cell(2, 0).text == "b2c0"
    assert result_tbl.table.cell(2, 2).text == "b2c2"


def test_set_table_unmerges_header_row_when_llm_supplies_more_headers(
    tmp_path: Path,
):
    """
    Regression: Template Table 3 row 0 has gridSpan=2 on (0,1) + hMerge=1 on
    (0,2) — visually one header cell across cols 1-2. LLM sends 3 distinct
    headers ("Phase | Key Activities | Expected Outcome"). Engine should
    un-merge row 0 so every header lands in its own column. Body rows
    (no merges) stay intact.
    """
    from pptx import Presentation
    from pptx.util import Inches
    NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

    src = tmp_path / "merged_header.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tbl_shape = slide.shapes.add_table(3, 3, Inches(1), Inches(1), Inches(8), Inches(3))
    tbl_shape.name = "T"
    row0 = tbl_shape.table._tbl.findall(f"{{{NS}}}tr")[0]
    tcs = row0.findall(f"{{{NS}}}tc")
    tcs[1].set("gridSpan", "2")
    tcs[2].set("hMerge", "1")
    # Seed stale text
    for r in range(3):
        for c in range(3):
            tbl_shape.table.cell(r, c).text = f"x-{r}{c}"
    prs.save(str(src))

    out = tmp_path / "regen.pptx"
    engine = PptxEngine()
    engine.assemble_deck(str(src), [0], [{
        "modifications": [
            {"action": "set_table_data", "shape_name": "T",
             "rows": [
                 ["Phase", "Key Activities", "Expected Outcome"],
                 ["Planning", "Scope docs", "Roadmap"],
                 ["Migration", "Data moves", "Clean data"],
             ]},
        ],
    }], str(out))

    result_prs = Presentation(str(out))
    result_tbl = next(s for s in result_prs.slides[0].shapes if s.has_table)
    # All 3 headers land
    assert result_tbl.table.cell(0, 0).text == "Phase"
    assert result_tbl.table.cell(0, 1).text == "Key Activities"
    assert result_tbl.table.cell(0, 2).text == "Expected Outcome"
    # Body rows get all 3 cells too
    assert result_tbl.table.cell(1, 0).text == "Planning"
    assert result_tbl.table.cell(1, 2).text == "Roadmap"
    # And the merge attrs are gone from row 0
    row0 = result_tbl.table._tbl.findall(f"{{{NS}}}tr")[0]
    for ci, tc in enumerate(row0.findall(f"{{{NS}}}tc")):
        assert not tc.get("gridSpan"), f"(0,{ci}) still has gridSpan"
        assert not tc.get("hMerge"), f"(0,{ci}) still has hMerge"


def test_unmerge_header_row_noop_when_merge_leaves_enough_cells(tmp_path: Path):
    """
    Don't strip merges we don't have to: if the template's header row has
    enough VISIBLE cells for the LLM's values, leave the merge alone.
    """
    from pptx import Presentation
    from pptx.util import Inches
    NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

    src = tmp_path / "keep_merge.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tbl_shape = slide.shapes.add_table(2, 3, Inches(1), Inches(1), Inches(8), Inches(2))
    tbl_shape.name = "T"
    row0 = tbl_shape.table._tbl.findall(f"{{{NS}}}tr")[0]
    tcs = row0.findall(f"{{{NS}}}tc")
    tcs[1].set("gridSpan", "2")
    tcs[2].set("hMerge", "1")
    for r in range(2):
        for c in range(3):
            tbl_shape.table.cell(r, c).text = f"s-{r}{c}"
    prs.save(str(src))

    out = tmp_path / "regen_keep.pptx"
    engine = PptxEngine()
    engine.assemble_deck(str(src), [0], [{
        "modifications": [
            {"action": "set_table_data", "shape_name": "T",
             # Only 2 header values — matches the 2 visible header cells
             "rows": [["Phase", "Notes"], ["r1c0", "r1c1", "r1c2"]]},
        ],
    }], str(out))

    result_prs = Presentation(str(out))
    result_tbl = next(s for s in result_prs.slides[0].shapes if s.has_table)
    row0 = result_tbl.table._tbl.findall(f"{{{NS}}}tr")[0]
    tcs_after = row0.findall(f"{{{NS}}}tc")
    assert tcs_after[1].get("gridSpan") == "2", "merge was stripped unnecessarily"
    assert tcs_after[2].get("hMerge") == "1"


def test_expanded_columns_do_not_share_colIds_with_original(
    synthetic_template: Path, tmp_path: Path,
):
    """
    Regression: cloning the last <a:gridCol>/<a:tc> and keeping its <a:extLst>
    makes the new column share PowerPoint's <a16:colId> with the original.
    PowerPoint then paints the cloned column under the "last column" emphasis
    style (lighter blue, invisible text) even when tblPr.lastCol isn't set.
    The engine must strip <a:extLst> from clones so the new column renders as
    an ordinary body column.
    """
    import re
    out = tmp_path / "out_noextids.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": []},
        {"modifications": [{"action": "replace_text", "shape_name": "SlideTitle",
                            "new_text": "T"}]},
        {"modifications": [
            {"action": "set_table_data", "shape_name": "MainTable",
             "rows": [["a", "b", "c", "d"], ["1", "2", "3", "4"]]},
        ]},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))

    # Read the raw XML of slide3's table to check colIds
    import zipfile
    with zipfile.ZipFile(str(out)) as zf:
        names = [n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
        names.sort()
        slide_xml = zf.read(names[2]).decode()  # slide 3 (0-indexed 2)

    # Find every colId value
    col_ids = re.findall(r'<a16:colId[^/]*val="(\d+)"', slide_xml)
    assert len(col_ids) == len(set(col_ids)), (
        f"expanded gridCol cloned the original's <a16:colId> — duplicates: {col_ids}"
    )


def test_table_expands_columns_when_data_wider_than_template(
    synthetic_template: Path, tmp_path: Path,
):
    """
    Template has a 3-column table. Provide 4-column data. Expect 4-column output.
    """
    out = tmp_path / "out_table.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": []},
        {"modifications": [
            {"action": "replace_text", "shape_name": "SlideTitle", "new_text": "Title"},
        ]},
        {"modifications": [
            {"action": "set_table_data", "shape_name": "MainTable",
             "rows": [
                 ["Role", "Level", "Allocation", "Hours"],
                 ["PM", "Sr", "50%", "20"],
                 ["Dev", "Mid", "100%", "40"],
             ]},
        ]},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))

    prs = Presentation(str(out))
    # Slide 2 (index 2) should have the table
    table_shape = next(s for s in prs.slides[2].shapes if s.has_table)
    cols = len(table_shape.table.columns)
    rows = len(table_shape.table.rows)

    assert cols >= 4, f"expected at least 4 columns, got {cols}"
    assert rows == 3, f"expected 3 rows, got {rows}"
    # Header row landed correctly
    headers = [table_shape.table.cell(0, c).text.strip() for c in range(cols)]
    assert headers[:4] == ["Role", "Level", "Allocation", "Hours"]


def test_table_preserves_header_when_columns_expand(
    synthetic_template: Path, tmp_path: Path,
):
    """
    When expanding columns, the cloned cells should inherit the template's
    last-column styling (via XML deepcopy). We check that content lands and the
    file still opens.
    """
    out = tmp_path / "out_table2.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": []},
        {"modifications": [{"action": "replace_text", "shape_name": "SlideTitle",
                            "new_text": "T"}]},
        {"modifications": [
            {"action": "set_table_data", "shape_name": "MainTable",
             "rows": [
                 ["A", "B", "C", "D", "E"],
                 ["1", "2", "3", "4", "5"],
             ]},
        ]},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))

    prs = Presentation(str(out))
    tbl = next(s for s in prs.slides[2].shapes if s.has_table).table
    assert len(tbl.columns) >= 5
    header = [tbl.cell(0, c).text.strip() for c in range(len(tbl.columns))]
    assert header[:5] == ["A", "B", "C", "D", "E"]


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


def test_set_table_preserves_template_fill_and_font_color(
    tmp_path: Path,
):
    """
    Regression for the preview-vs-PowerPoint mismatch on Table 34 slide 4:
    the template has a dark-navy solidFill baked into cells AND run-level
    `<a:schemeClr val="bg1"/>` (a theme color reference — usually resolves
    to white) on the runs' `<a:rPr>`. python-pptx's Font API doesn't round-
    trip theme colors or theme font refs, so the old capture-then-rewrite
    approach silently lost them and replacement text came back as default
    black on dark navy — invisible.

    The engine now preserves the template's `<a:rPr>` XML verbatim (theme
    colors, theme fonts, size, bold…), swapping only the `<a:t>` text. We
    verify both paths:
      a) explicit srgbClr font color survives
      b) schemeClr font color survives (the hard case)
    Plus the cell fill is untouched — the template's theme color is kept.
    """
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches
    from lxml import etree
    NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

    src = tmp_path / "styled_template.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tbl_shape = slide.shapes.add_table(2, 2, Inches(1), Inches(1), Inches(6), Inches(2))
    tbl_shape.name = "T"

    # Cell (1,0): dark fill, explicit srgbClr white font
    c_srgb = tbl_shape.table.cell(1, 0)
    c_srgb.fill.solid(); c_srgb.fill.fore_color.rgb = RGBColor(0x00, 0x3D, 0x5B)
    c_srgb.text_frame.text = "srgb-old"
    run = c_srgb.text_frame.paragraphs[0].runs[0]
    run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    run.font.bold = True

    # Cell (1,1): dark fill, theme-color (schemeClr bg1) font via raw XML
    c_scheme = tbl_shape.table.cell(1, 1)
    c_scheme.fill.solid(); c_scheme.fill.fore_color.rgb = RGBColor(0x00, 0x3D, 0x5B)
    c_scheme.text_frame.text = "scheme-old"
    # Force rPr creation by setting any run property, then inject schemeClr
    from pptx.util import Pt as _Pt
    c_scheme.text_frame.paragraphs[0].runs[0].font.size = _Pt(14)
    rpr = c_scheme.text_frame.paragraphs[0].runs[0]._r.find(f"{{{NS}}}rPr")
    assert rpr is not None
    sf = etree.SubElement(rpr, f"{{{NS}}}solidFill")
    etree.SubElement(sf, f"{{{NS}}}schemeClr", attrib={"val": "bg1"})

    # Fill remaining cells with plain text
    for r_i, c_i in ((0, 0), (0, 1)):
        tbl_shape.table.cell(r_i, c_i).text = f"hdr-{r_i}{c_i}"
    prs.save(str(src))

    # Run the engine's _set_table path
    out = tmp_path / "regen.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": [
            {"action": "set_table_data", "shape_name": "T",
             "rows": [["H1", "H2"], ["v1", "v2"]]},
        ]},
    ]
    engine.assemble_deck(str(src), [0], contents, str(out))

    result_prs = Presentation(str(out))
    result_tbl = next(s for s in result_prs.slides[0].shapes if s.has_table)

    # Both styled cells keep their solidFill
    for (r_i, c_i) in ((1, 0), (1, 1)):
        tcPr = result_tbl.table.cell(r_i, c_i)._tc.find(f"{{{NS}}}tcPr")
        assert tcPr is not None and tcPr.find(f"{{{NS}}}solidFill") is not None, (
            f"cell ({r_i},{c_i}) lost its <a:solidFill> — theme color stripped"
        )

    # Cell (1,0): explicit srgbClr survives
    cell_a = result_tbl.table.cell(1, 0)
    assert cell_a.text == "v1"
    rpr_a = cell_a.text_frame.paragraphs[0].runs[0]._r.find(f"{{{NS}}}rPr")
    srgb = rpr_a.find(f".//{{{NS}}}srgbClr")
    assert srgb is not None and srgb.get("val") == "FFFFFF", (
        "explicit white srgbClr font color was not preserved"
    )

    # Cell (1,1): schemeClr (theme bg1) survives — the hard case
    cell_b = result_tbl.table.cell(1, 1)
    assert cell_b.text == "v2"
    rpr_b = cell_b.text_frame.paragraphs[0].runs[0]._r.find(f"{{{NS}}}rPr")
    scheme = rpr_b.find(f".//{{{NS}}}schemeClr")
    assert scheme is not None and scheme.get("val") == "bg1", (
        "theme-color (<a:schemeClr val=\"bg1\"/>) font color was not preserved — "
        "this is the case PowerPoint actually renders dark-navy-footer-row text in"
    )


def test_table_keeps_column_count_when_data_narrower(
    synthetic_template: Path, tmp_path: Path,
):
    """
    Provide 2-column data into a 3-column template. Should keep 3 columns
    (don't shrink), fill unused column with empty text.
    """
    out = tmp_path / "out_table3.pptx"
    engine = PptxEngine()
    contents = [
        {"modifications": []},
        {"modifications": [{"action": "replace_text", "shape_name": "SlideTitle",
                            "new_text": "T"}]},
        {"modifications": [
            {"action": "set_table_data", "shape_name": "MainTable",
             "rows": [["Narrow A", "Narrow B"], ["1", "2"]]},
        ]},
    ]
    engine.assemble_deck(str(synthetic_template), [0, 1, 2], contents, str(out))

    prs = Presentation(str(out))
    tbl = next(s for s in prs.slides[2].shapes if s.has_table).table
    assert len(tbl.columns) == 3, "should keep template column count for narrower data"
    # 3rd column should be empty in the filled rows
    assert tbl.cell(0, 2).text.strip() == ""
    assert tbl.cell(1, 2).text.strip() == ""
