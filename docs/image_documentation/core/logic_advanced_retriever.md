[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Advanced Retrieval Logic Flow

This document details the multi-stage retrieval pipeline used to find the most relevant document chunks for a given query.

## Retrieval Pipeline Overview

The `AdvancedRetriever` orchestrates a sequence of opt-in stages that transform the user's query into a set of high-quality candidate chunks.

```mermaid
flowchart TD
    Start([User Query]) --> Rewriter{Query Rewriting\nEnabled?}
    
    Rewriter -->|"Yes"| QR[QueryRewriter\nGenerate N variants]
    Rewriter -->|"No"| Single[Original Query Only]
    
    QR --> Hybrid[Hybrid Search\nVector + Keyword]
    Single --> Hybrid
    
    Hybrid --> Dedup[Deduplication\nHash + Content Prefix]
    
    Dedup --> Filter{File Filter\nProvided?}
    Filter -->|"Yes"| FF[Apply Filename Filter]
    Filter -->|"No"| RerankCheck
    FF --> RerankCheck
    
    RerankCheck{Reranking\nEnabled?}
    RerankCheck -->|"Yes"| Reranker[LLM or Cohere Reranker\nScore Top-N Candidates]
    RerankCheck -->|"No"| TopK[Select Top-K]
    
    Reranker --> TopK
    TopK --> End([List of Documents])
```

## Key Pipeline Stages

### 1. Query Rewriting (Optional)
If enabled, the `QueryRewriter` uses a fast LLM to generate multiple variations of the original question.
- **Goal**: To overcome poor query phrasing and capture different synonyms or perspectives.
- **Logic**: Each variation is used for a separate search call, and the results are combined.

### 2. Hybrid Search
The system performs a search that combines semantic vector similarity with traditional keyword (BM25) matching.
- **Goal**: To capture both the "meaning" of the query and specific technical terms or unique identifiers.
- **Filters**: The search is constrained by OData filters (e.g., `is_anonymized eq 'false'`, `document_category eq 'SOW'`).

### 3. Deduplication
Combines results from multiple queries (if rewriting was used) and removes duplicate chunks.
- **Logic**: Deduplication is based on a composite key: `(file_hash, first_100_chars_of_content)`.

### 4. Re-ranking (Optional)
The top `candidate_count` results are sent to a re-ranker (either a specialized Cohere model or an LLM-based scoring prompt).
- **Goal**: To perform a more expensive, high-precision evaluation of the candidates to ensure the absolute best chunks are at the top.
- **Logic**: The re-ranker returns the final `top_k` documents in descending order of relevance.

## Implementation Details

| Stage | Class/Method | Notes |
| :--- | :--- | :--- |
| **Search** | `_search_single()` | Falls back to pure vector search if the hybrid search call fails. |
| **OData Filter** | `retrieve()` | Automatically includes chunks with empty/null `document_category` to ensure legacy compatibility. |
| **File Filter** | `_apply_file_filter()` | A case-insensitive substring match on the `original_filename` metadata field. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
