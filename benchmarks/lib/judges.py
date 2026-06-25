"""PII judge: OpenAI-model judging, JSON parsing, and Opus-judgment loading."""

import json
import sys

ALLOWED_TYPES = {"PERSON", "ORG", "EMAIL", "PHONE", "DATE", "ADDRESS",
                 "FINANCIAL", "PERCENTAGE"}

JUDGE_PROMPT = (
    "You are a privacy auditor. List every piece of personally identifiable or "
    "sensitive information (PII) that appears in the document below.\n"
    "Include: person names, organization/company names, email addresses, phone "
    "numbers, dates, physical addresses, financial amounts, and percentages.\n\n"
    "Return ONLY a JSON array. Each item is an object with exactly two keys:\n"
    '  "value": the exact text as it appears in the document\n'
    '  "type":  one of PERSON, ORG, EMAIL, PHONE, DATE, ADDRESS, FINANCIAL, PERCENTAGE\n'
    "If there is no PII, return [].\n\n"
    "Document:\n"
    "{document}\n\n"
    "JSON array:"
)


def _normalize_items(raw) -> list:
    """Keep only well-formed {value, type} dicts; uppercase the type."""
    out = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        value = item.get("value")
        if not isinstance(value, str) or not value.strip():
            continue
        ftype = str(item.get("type", "")).upper().strip()
        if ftype not in ALLOWED_TYPES:
            ftype = "OTHER"
        out.append({"value": value.strip(), "type": ftype})
    return out


def parse_judge_json(text: str) -> list:
    """Extract and parse the first JSON array from an LLM response."""
    if not text:
        return []
    # Assumes a single JSON array (the prompt requests exactly one); multi-array output falls back to [].
    start = text.find("[")
    end = text.rfind("]")
    if start < 0 or end <= start:
        return []
    try:
        raw = json.loads(text[start:end + 1])
    except (json.JSONDecodeError, TypeError):
        return []
    return _normalize_items(raw)


def load_opus_judge(path: str) -> list:
    """Load and validate an Opus judgment JSON file."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except FileNotFoundError:
        raise ValueError(f"Opus judge file not found: {path}")
    except json.JSONDecodeError as e:
        raise ValueError(f"Opus judge file is not valid JSON ({path}): {e}")
    items = _normalize_items(raw)
    if not items:
        raise ValueError(
            f"Opus judge file {path} contained no valid {{value, type}} items."
        )
    return items


def run_openai_judge(text: str, llm, max_chars: int = 30000) -> list:
    """Run a judge LLM over (capped) document text and parse its PII list."""
    prompt = JUDGE_PROMPT.format(document=(text or "")[:max_chars])
    response = llm.invoke(prompt)
    content = getattr(response, "content", str(response))
    return parse_judge_json(content)


def run_openai_judge_safe(text: str, llm, max_chars: int = 30000) -> tuple:
    """Like run_openai_judge, but never raises.

    Returns (fields, True) on success, or ([], False) on any exception,
    printing a warning to stderr.
    """
    try:
        fields = run_openai_judge(text, llm, max_chars)
        return fields, True
    except Exception as exc:
        print(f"WARNING: judge call failed: {exc}", file=sys.stderr)
        return [], False
