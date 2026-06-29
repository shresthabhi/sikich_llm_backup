from benchmarks.lib import matching as m


def test_normalize_lowercases_strips_and_collapses():
    assert m.normalize("  Acme   Corporation, Inc.  ") == "acme corporation, inc"


def test_best_score_identical_is_100():
    assert m.best_score("Acme Corp", "Acme Corp") == 100


def test_best_score_subset_is_high():
    # token_set_ratio treats "Acme" as a subset of "Acme Corporation Inc"
    assert m.best_score("Acme", "Acme Corporation Inc") >= 85


def test_is_match_finds_close_candidate():
    matched, score = m.is_match("Acme Corp", ["totally other", "ACME  CORP"], threshold=85)
    assert matched is True
    assert score >= 85


def test_is_match_returns_false_when_no_candidate_close():
    matched, score = m.is_match("Acme Corp", ["unrelated"], threshold=85)
    assert matched is False


def test_compute_recall_excludes_financial_types():
    containing = [
        {"value": "Acme Corp", "type": "ORG"},
        {"value": "Jane Doe", "type": "PERSON"},
        {"value": "$1,000,000", "type": "FINANCIAL"},
    ]
    discovered = [{"value": "ACME CORP", "type": "ORG"}]
    result = m.compute_recall(containing, discovered)
    assert result["total"] == 2          # financial excluded
    assert result["matched"] == 1        # only Acme matched
    assert result["pct"] == 50.0
    assert {"value": "Jane Doe", "type": "PERSON"} in result["missed"]


def test_compute_recall_pct_none_when_no_entity_fields():
    result = m.compute_recall([{"value": "$5", "type": "FINANCIAL"}], [])
    assert result["total"] == 0
    assert result["pct"] is None


def test_compute_recall_includes_financial_when_requested():
    containing = [
        {"value": "Acme Corp", "type": "ORG"},
        {"value": "Jane Doe", "type": "PERSON"},
        {"value": "$1,000,000", "type": "FINANCIAL"},
        {"value": "15%", "type": "PERCENTAGE"},
    ]
    discovered = [
        {"value": "ACME CORP", "type": "ORG"},
        {"value": "$1,000,000", "type": "FINANCIAL"},
    ]
    result = m.compute_recall(containing, discovered,
                              types=m.ENTITY_TYPES_WITH_FINANCIAL)
    assert result["total"] == 4           # financial + percentage now count
    assert result["matched"] == 2         # Acme + the money value
    assert result["pct"] == 50.0
