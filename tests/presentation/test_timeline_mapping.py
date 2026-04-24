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
