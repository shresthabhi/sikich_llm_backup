"""Tests for `chart_builder._map_item_to_columns` — the robust item-to-column
mapper added to fix the timeline chart mis-alignment bug.

Scenario that motivated this: the template renders timeline columns like
"Week 1-2", "Week 3-8", "Week 9-12", "Week 13-14", "Week 15-16". The LLM
produced off-by-one integer indices and the Configuration / Training phases
landed in the wrong columns. The mapper now accepts several input formats so
the engine can resolve column positions correctly regardless of the LLM's
format choice.
"""

from __future__ import annotations

import pytest

from core.presentation.chart_builder import (
    _map_item_to_columns,
    _parse_range,
)

COLUMNS = ["Week 1-2", "Week 3-8", "Week 9-12", "Week 13-14", "Week 15-16"]
COL_RANGES = [_parse_range(c) for c in COLUMNS]


def test_parse_range_various_formats():
    assert _parse_range("Week 1-2") == (1, 2)
    assert _parse_range("Week 3–8") == (3, 8)     # en-dash
    assert _parse_range("Week 3—8") == (3, 8)     # em-dash
    assert _parse_range("1 to 5") == (1, 5)
    assert _parse_range("Month 3") == (3, 3)
    assert _parse_range("Phase A") is None
    assert _parse_range("") is None
    assert _parse_range(None) is None


def test_map_single_column_label():
    # Configuration phase spans Week 9-12 (the 3rd column, index 2)
    out = _map_item_to_columns({"column": "Week 9-12"}, COLUMNS, COL_RANGES)
    assert out == (2, 3)


def test_map_multiple_column_labels():
    # A phase spanning Week 13-14 AND Week 15-16 (indices 3 and 4)
    out = _map_item_to_columns(
        {"columns": ["Week 13-14", "Week 15-16"]}, COLUMNS, COL_RANGES,
    )
    assert out == (3, 5)  # end is exclusive


def test_map_start_end_week_numeric():
    # Configuration = weeks 9..12 → column index 2 only
    out = _map_item_to_columns(
        {"start_week": 9, "end_week": 12}, COLUMNS, COL_RANGES,
    )
    assert out == (2, 3)

    # Data migration = weeks 3..8 → column index 1 only
    out = _map_item_to_columns(
        {"start_week": 3, "end_week": 8}, COLUMNS, COL_RANGES,
    )
    assert out == (1, 2)

    # A phase that spans more than one column by week numbers:
    # weeks 5..14 covers Week 3-8 (idx 1), Week 9-12 (idx 2), Week 13-14 (idx 3)
    out = _map_item_to_columns(
        {"start_week": 5, "end_week": 14}, COLUMNS, COL_RANGES,
    )
    assert out == (1, 4)


def test_map_from_label_range_string():
    out = _map_item_to_columns(
        {"label": "Configuration", "label_range": "Week 9-12"}, COLUMNS, COL_RANGES,
    )
    assert out == (2, 3)


def test_map_falls_back_to_integer_indices():
    # No label/column/week fields — raw indices are used (backward compat)
    out = _map_item_to_columns({"start": 3, "end": 4}, COLUMNS, COL_RANGES)
    assert out == (3, 4)


def test_map_returns_none_when_nothing_matches():
    # Nothing the mapper can reason about
    out = _map_item_to_columns({"label": "Ambiguous"}, COLUMNS, COL_RANGES)
    assert out is None


def test_real_world_off_by_one_scenario_is_corrected():
    """
    Reproduces the observed bug: the LLM sent `start=3, end=4` for the
    Configuration phase whose actual weeks are 9-12. The mapper should PREFER
    label/week-based routing (the correct column 2) over the buggy integer
    indices the LLM provided.
    """
    item = {
        "label": "Configuration Phase",
        "label_range": "Week 9-12",   # correct source of truth
        "start": 3, "end": 4,          # buggy indices the LLM emitted
    }
    out = _map_item_to_columns(item, COLUMNS, COL_RANGES)
    assert out == (2, 3), (
        "Mapper should prefer the unambiguous label range over the LLM's "
        "off-by-one integer indices."
    )


def test_map_from_columns_list_spanning_edge_columns():
    # First + last columns
    out = _map_item_to_columns(
        {"columns": ["Week 1-2", "Week 15-16"]}, COLUMNS, COL_RANGES,
    )
    assert out == (0, 5)


# ── Proportional column widths ──────────────────────────────────────

from core.presentation.chart_builder import _compute_column_layout


def test_compute_column_layout_proportional_16_week_scenario():
    """Classic 16-week Gantt: Week 1-2, Week 3-8, Week 9-12, Week 13-14,
    Week 15-16 — durations 2/6/4/2/2. Widths should follow that ratio
    and sum exactly to chart_width."""
    chart_width = 10_000_000
    widths, offsets = _compute_column_layout(COL_RANGES, chart_width)
    # Ratio 2:6:4:2:2 → fractions 1/8 : 3/8 : 1/4 : 1/8 : 1/8
    assert widths[1] == 3 * widths[0]               # 6 weeks : 2 weeks
    assert widths[2] == 2 * widths[0]               # 4 weeks : 2 weeks
    assert widths[3] == widths[0]                    # 2 weeks : 2 weeks
    assert widths[4] == widths[0]
    assert sum(widths) == chart_width                # no leakage
    assert offsets[0] == 0
    assert offsets[-1] == chart_width
    # col_offsets[j+1] - col_offsets[j] == col_widths[j]
    for j in range(len(widths)):
        assert offsets[j + 1] - offsets[j] == widths[j]


def test_compute_column_layout_falls_back_to_equal_widths():
    """Any unparseable label forces equal widths across the whole chart."""
    chart_width = 9_000_000
    col_ranges = [_parse_range(c) for c in ["Jan", "Feb", "Phase A"]]
    widths, offsets = _compute_column_layout(col_ranges, chart_width)
    # First two columns equal, third gets remainder to balance rounding
    assert widths[0] == widths[1] == 3_000_000
    assert sum(widths) == chart_width
    assert offsets[-1] == chart_width


def test_compute_column_layout_mixed_parseable_unparseable_falls_back():
    """Even one unparseable label disables proportional mode."""
    chart_width = 12_000_000
    col_ranges = [_parse_range(c) for c in ["Week 1-2", "Kickoff", "Week 3-8"]]
    widths, offsets = _compute_column_layout(col_ranges, chart_width)
    assert widths[0] == widths[1] == widths[2] == 4_000_000  # equal, not proportional


def test_compute_column_layout_handles_single_week_column():
    """Week 3-3 (1 week) should get a non-zero width (we clamp to ≥ 1 unit)."""
    chart_width = 8_000_000
    col_ranges = [_parse_range(c) for c in ["Week 1", "Week 2-5"]]
    widths, offsets = _compute_column_layout(col_ranges, chart_width)
    # 1 week vs 4 weeks = 1:4 → 20% / 80%
    assert widths[0] == 1_600_000
    assert widths[1] == 6_400_000
    assert sum(widths) == chart_width


def test_compute_column_layout_empty_input():
    widths, offsets = _compute_column_layout([], 1_000_000)
    assert widths == []
    assert offsets == [0]


def test_proportional_widths_yield_proportional_bar_spans():
    """Integration check: a bar with start=1, end=3 (Week 3-8 + Week 9-12 =
    10 weeks) should span col_offsets[1]..col_offsets[3], which in the
    16-week scenario is 10/16 of chart_width. Under the old equal-width
    math, the same bar would occupy only 2/5 = 40%."""
    chart_width = 16_000_000  # 1M per week for easy arithmetic
    widths, offsets = _compute_column_layout(COL_RANGES, chart_width)
    # Bar spanning columns 1..3 (Week 3-8 + Week 9-12) = 10 weeks
    start, end = 1, 3
    bar_span = offsets[end] - offsets[start]
    assert bar_span == 10_000_000, (
        f"bar spanning 10 weeks in a 16-week chart should take 10/16 of "
        f"chart_width (10,000,000 EMU); got {bar_span}. Equal-width math "
        f"would have given 2/5 × 16M = 6.4M — exactly the bug this fix "
        f"addresses."
    )
