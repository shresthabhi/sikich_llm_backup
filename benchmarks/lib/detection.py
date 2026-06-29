"""System-side detection, redaction, and leak (survival) checks for the benchmark."""

from benchmarks.lib.matching import normalize

# Map system-emitted labels to the benchmark taxonomy (case-insensitive keys).
_LABEL_ALIASES = {"MONEY": "FINANCIAL"}


def to_field(entity: dict) -> dict:
    """Convert a discover_entities() dict to a benchmark field dict."""
    label = entity.get("label", "")
    label = _LABEL_ALIASES.get(label.upper(), label)
    return {
        "value": entity.get("name", ""),
        "type": label,
        "confidence": entity.get("confidence"),
        "source": entity.get("source_type"),
    }


def run_system_detection(text: str, anonymizer, fast_llm, use_llm_extraction: bool) -> list:
    """Run the app's entity discovery and map results to benchmark fields."""
    entities = anonymizer.discover_entities(
        text, llm=fast_llm, use_llm_extraction=use_llm_extraction,
    )
    return [to_field(e) for e in entities]


def run_redaction(text: str, fields: list, anonymizer) -> tuple:
    """Redact text using detected fields as the approved entity list."""
    approved = [{"name": f["value"], "label": f.get("type", "ORG")} for f in fields]
    redacted, stats = anonymizer.redact_text(text, approved_names=approved)
    return redacted, stats


def survival_check(fields: list, redacted_text: str) -> list:
    """Flag detected fields whose value still appears in the redacted text."""
    haystack = normalize(redacted_text)
    out = []
    for f in fields:
        needle = normalize(f["value"])
        survived = bool(needle) and needle in haystack
        out.append({"value": f["value"], "type": f.get("type", ""),
                    "survived": survived})
    return out
