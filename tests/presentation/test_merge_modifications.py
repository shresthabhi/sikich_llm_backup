"""Tests for PresentationService._merge_modifications.

Issue 3b: when the LLM returns slide_contents keyed differently than the
affected positions (e.g. integer vs string, 'pos_3' prefix, whitespace), the
merge should either:
  * resolve via key normalization, OR
  * raise PresentationMergeError so the caller can surface a real error instead
    of silently rebuilding the same deck.
"""

from __future__ import annotations

import logging

import pytest

from core.services.presentation_service import (
    PresentationService,
    PresentationMergeError,
)


def _bare_service() -> PresentationService:
    """Instantiate the service without calling __init__ (no repo/LLM needed)."""
    svc = object.__new__(PresentationService)
    svc.logger = logging.getLogger("test_merge_modifications")
    return svc


def test_merge_resolves_integer_key_against_affected_position():
    svc = _bare_service()
    original_lineup = [{"pos_key": "0", "slide_id": "s0"}, {"pos_key": "1", "slide_id": "s1"}]
    original_contents = {"0": {"modifications": [{"action": "replace_text", "shape_name": "X", "new_text": "old"}]}}

    llm_lineup = [
        {"pos_key": "0", "slide_id": "s0"},
        {"pos_key": "1", "slide_id": "s1"},
    ]
    # LLM used integer keys instead of string — merge should still find them
    llm_contents = {1: {"modifications": [{"action": "replace_text", "shape_name": "X", "new_text": "new"}]}}
    affected = [1]

    new_lineup, new_contents = svc._merge_modifications(
        llm_lineup, llm_contents, original_lineup, original_contents, affected, "content_edit"
    )
    assert new_contents["1"]["modifications"][0]["new_text"] == "new"


def test_merge_resolves_prefixed_keys():
    svc = _bare_service()
    original_lineup = [{"pos_key": "0"}, {"pos_key": "1"}, {"pos_key": "2"}]
    original_contents = {}

    llm_lineup = original_lineup
    llm_contents = {
        "pos_2": {"modifications": [{"action": "replace_text", "shape_name": "T", "new_text": "hit"}]}
    }
    affected = [2]

    _, new_contents = svc._merge_modifications(
        llm_lineup, llm_contents, original_lineup, original_contents, affected, "content_edit"
    )
    assert new_contents["2"]["modifications"][0]["new_text"] == "hit"


def test_merge_raises_when_no_affected_position_matches_any_key():
    """
    The silent-drop bug: LLM returns content keyed '5' but affected=[2]. Before
    the fix the merge silently kept original content and the PPTX rebuild
    produced identical bytes; the user saw a blink with no real change. After
    the fix this raises and the caller yields a real error.
    """
    svc = _bare_service()
    original_lineup = [{"pos_key": "0"}, {"pos_key": "1"}, {"pos_key": "2"}]
    original_contents = {
        "2": {"modifications": [{"action": "replace_text", "shape_name": "X", "new_text": "old"}]}
    }

    llm_lineup = original_lineup
    llm_contents = {
        "5": {"modifications": [{"action": "replace_text", "shape_name": "X", "new_text": "oops-wrong-key"}]}
    }
    affected = [2]

    with pytest.raises(PresentationMergeError):
        svc._merge_modifications(
            llm_lineup, llm_contents, original_lineup, original_contents, affected, "content_edit"
        )


def test_merge_does_not_raise_on_partial_match():
    """If at least one affected position resolves, we proceed (partial apply)."""
    svc = _bare_service()
    original_lineup = [{"pos_key": "0"}, {"pos_key": "1"}, {"pos_key": "2"}]
    original_contents = {}

    llm_lineup = original_lineup
    llm_contents = {
        "1": {"modifications": [{"action": "replace_text", "shape_name": "X", "new_text": "landed"}]}
    }
    affected = [1, 2]  # position 2 missing from llm_contents, 1 matches

    _, new_contents = svc._merge_modifications(
        llm_lineup, llm_contents, original_lineup, original_contents, affected, "content_edit"
    )
    assert new_contents["1"]["modifications"][0]["new_text"] == "landed"
