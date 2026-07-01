from benchmarks.lib import detection


class _FakeAnonymizer:
    def __init__(self):
        self.discover_args = None
        self.redact_args = None

    def discover_entities(self, text, llm=None, use_llm_extraction=False):
        self.discover_args = {"text": text, "llm": llm,
                              "use_llm_extraction": use_llm_extraction}
        return [{"name": "Acme Corp", "label": "ORG",
                 "source_type": "ner", "confidence": 0.9}]

    def redact_text(self, text, approved_names=None, mapper=None):
        self.redact_args = {"text": text, "approved_names": approved_names}
        return ("[ENTITY_001] did things", {"exact_matches": 1, "fuzzy_matches": 0,
                "financial_values_redacted": 0, "total_redactions": 1})


def test_to_field_maps_keys():
    out = detection.to_field({"name": "Bob", "label": "PERSON",
                              "source_type": "ner", "confidence": 0.8})
    assert out == {"value": "Bob", "type": "PERSON",
                   "confidence": 0.8, "source": "ner"}


def test_run_system_detection_passes_flags_and_maps():
    anon = _FakeAnonymizer()
    fields = detection.run_system_detection("Acme Corp did things", anon,
                                            fast_llm="LLM", use_llm_extraction=True)
    assert anon.discover_args["use_llm_extraction"] is True
    assert anon.discover_args["llm"] == "LLM"
    assert fields == [{"value": "Acme Corp", "type": "ORG",
                       "confidence": 0.9, "source": "ner"}]


def test_run_redaction_builds_approved_names():
    anon = _FakeAnonymizer()
    fields = [{"value": "Acme Corp", "type": "ORG", "confidence": 0.9, "source": "ner"}]
    redacted, stats = detection.run_redaction("Acme Corp did things", fields, anon)
    assert anon.redact_args["approved_names"] == [{"name": "Acme Corp", "label": "ORG"}]
    assert stats["total_redactions"] == 1
    assert "[ENTITY_001]" in redacted


def test_to_field_maps_money_to_financial():
    out = detection.to_field({"name": "$1,000,000", "label": "MONEY",
                              "source_type": "regex", "confidence": 1.0})
    assert out["type"] == "FINANCIAL"


def test_to_field_leaves_percentage_unchanged():
    out = detection.to_field({"name": "5%", "label": "PERCENTAGE",
                              "source_type": "regex", "confidence": 1.0})
    assert out["type"] == "PERCENTAGE"


def test_survival_check_flags_leaks():
    fields = [{"value": "Acme Corp", "type": "ORG"},
              {"value": "Jane Doe", "type": "PERSON"}]
    redacted = "[ENTITY_001] worked with Jane Doe yesterday"
    out = detection.survival_check(fields, redacted)
    survived = {f["value"]: f["survived"] for f in out}
    assert survived["Acme Corp"] is False
    assert survived["Jane Doe"] is True
