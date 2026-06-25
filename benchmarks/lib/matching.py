"""Normalization, fuzzy matching, and recall computation for the benchmark."""

import re
import string
from rapidfuzz import fuzz

ENTITY_TYPES = ("PERSON", "ORG", "EMAIL", "PHONE", "DATE", "ADDRESS")
FINANCIAL_TYPES = ("FINANCIAL", "PERCENTAGE")

_PUNCT = string.punctuation + " "


def normalize(value: str) -> str:
    """Lowercase, collapse whitespace, strip surrounding punctuation."""
    v = (value or "").lower().strip()
    v = re.sub(r"\s+", " ", v)
    v = v.strip(_PUNCT)
    return v


def best_score(a: str, b: str) -> float:
    """Fuzzy similarity (0-100) between two values after normalization."""
    return float(fuzz.token_set_ratio(normalize(a), normalize(b)))


def is_match(value: str, candidates: list, threshold: float = 85) -> tuple:
    """Return (matched, best_score) for value against a list of candidate strings."""
    best = 0.0
    for cand in candidates:
        score = best_score(value, cand)
        if score > best:
            best = score
    return (best >= threshold, best)


def compute_recall(containing: list, discovered: list, threshold: float = 85) -> dict:
    """Recall of discovered fields against containing (ground-truth) fields.

    Only ENTITY_TYPES fields count toward the denominator.
    """
    targets = [f for f in containing if f.get("type") in ENTITY_TYPES]
    discovered_values = [f.get("value", "") for f in discovered]

    hits, missed = [], []
    for field in targets:
        matched, _ = is_match(field.get("value", ""), discovered_values, threshold)
        (hits if matched else missed).append(field)

    total = len(targets)
    matched_count = len(hits)
    pct = round(matched_count / total * 100, 1) if total else None
    return {"matched": matched_count, "total": total, "pct": pct,
            "missed": missed, "hits": hits}
