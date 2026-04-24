"""Keyword-based query classifier for dynamic tool selection.

Classifies a user query into one or more categories so the agent can
bind only the relevant tools and prompt sections, reducing token overhead.

Categories:
    search     — general content questions (default)
    compare    — comparing documents side-by-side
    summary    — summarization / overview requests
    generate   — document generation from templates
    graph      — knowledge-graph / relationship questions
    collection — collection-level analysis
"""

import re
from typing import List

# ---------------------------------------------------------------------------
# Compiled patterns (module-level for performance)
# ---------------------------------------------------------------------------

_PATTERNS: List[tuple[str, re.Pattern]] = [
    (
        "compare",
        re.compile(
            r"\b(compare|comparison|difference|differences|differ|vs\.?|versus"
            r"|side[- ]by[- ]side|contrast)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "summary",
        re.compile(
            r"\b(summarize|summarise|summary|overview|tl;?dr|recap|gist"
            r"|what is this (document|file) about)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "generate",
        re.compile(
            r"\b(generate|create\s+.{0,30}(document|sow|proposal|report)"
            r"|template|like the|similar to|based on|draft"
            r"|use\s+.{0,20}as\s+(a\s+)?reference)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "graph",
        re.compile(
            r"\b(clients?|projects?|technology|technologies|relationship"
            r"|gremlin|knowledge\s+graph|who\s+are\s+our\s+clients"
            r"|what\s+clients)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "collection",
        re.compile(
            r"\b(collection|what do we have|how many documents"
            r"|inventory|what'?s missing|document\s+count"
            r"|give me an overview of (the|our) (collection|documents))\b",
            re.IGNORECASE,
        ),
    ),
]


def classify_query(query: str | None) -> List[str]:
    """Classify *query* into one or more tool-group categories.

    Returns a list of category strings.  Multiple categories may match for
    compound queries (e.g. "compare the client projects" → ["compare", "graph"]).

    Falls back to ``["search"]`` when nothing else matches or the input is
    empty / None.
    """
    if not query or not query.strip():
        return ["search"]

    matched: List[str] = []
    for category, pattern in _PATTERNS:
        if pattern.search(query):
            matched.append(category)

    # Always include "search" — its prompt section contains critical guidance
    # (broad-first search, retry/broaden, exhaustive mode) that applies to
    # every query type, not just pure search queries.
    if "search" not in matched:
        matched.insert(0, "search")

    return matched
