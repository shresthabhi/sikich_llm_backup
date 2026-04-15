[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Query Classifier Deep Dive

This document details the `QueryClassifier`, a lightweight intent-detection module that optimizes the RAG agent's performance by dynamically selecting relevant tools and prompt sections based on the user's query.

## Overview

The `QueryClassifier` is used to categorize user queries into one or more functional groups. This "pre-processing" step allows the agent to:
1.  **Reduce Token Overhead**: By only including prompt instructions relevant to the task.
2.  **Improve Accuracy**: By binding only the specific tools required (e.g., only binding graph tools if the query is about relationships).
3.  **Optimize Context**: By prioritizing specific retrieval strategies (e.g., side-by-side comparison logic).

## Classification Logic

Located in `core/agent/query_classifier.py`, the classifier currently uses an optimized keyword-based approach with pre-compiled regex patterns.

```mermaid
flowchart TD
    Start([User Query]) --> Match{Regex Match?}
    
    Match -->|"compare"| C[Compare Category]
    Match -->|"summary"| S[Summary Category]
    Match -->|"generate"| G[Generate Category]
    Match -->|"graph"| Gr[Graph Category]
    Match -->|"collection"| Co[Collection Category]
    
    C --> List[Match List]
    S --> List
    G --> List
    Gr --> List
    Co --> List
    
    Match -->|"No match"| Search[Search Category]
    Search --> List
    
    List --> Final[Always add 'search' fallback]
    Final --> End([Final Category List])
```

## Categories & Keywords

| Category | Intent | Key Patterns |
| :--- | :--- | :--- |
| **search** | General information retrieval. | *Always included as the baseline.* |
| **compare** | Side-by-side document analysis. | `compare`, `vs`, `difference`, `side-by-side` |
| **summary** | High-level overviews. | `summarize`, `recap`, `TL;DR`, `overview` |
| **generate** | Document creation from templates. | `generate`, `create report`, `SOW`, `draft` |
| **graph** | Relationship and entity analysis. | `clients`, `projects`, `relationship`, `knowledge graph` |
| **collection** | Meta-analysis of the library. | `inventory`, `document count`, `what's missing` |

## Integration with Agent

The classifier is called by the `AgentExecutor` (or the Orchestrator before starting the agent) to configure the LangGraph state.

```mermaid
sequenceDiagram
    participant U as User
    participant O as Orchestrator
    participant QC as QueryClassifier
    participant AE as AgentExecutor

    U->>O: "Compare the SOWs for Client X"
    O->>QC: classify_query(query)
    QC-->>O: ["search", "compare"]
    O->>AE: run_agent(query, categories=["search", "compare"])
    AE->>AE: Bind search_tools + compare_tools
    AE->>AE: Append [SEARCH_GUIDELINES] + [COMPARE_GUIDELINES]
    AE-->>U: Final Answer
```

## Implementation Details

- **Regex Performance**: Patterns are compiled at the module level to ensure sub-millisecond classification.
- **Compound Queries**: A single query like "Summarize and compare the project plans" will correctly return `["search", "summary", "compare"]`.
- **The "Search" Fallback**: The `search` category is always included because its prompt section contains foundational logic (e.g., "how to retry if no results are found") that is critical for all agent operations.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
