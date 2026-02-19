[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `retrieval` (NEW)

This document provides a detailed breakdown of the `core/retrieval` package, which was introduced to replace the single `vector_store.similarity_search()` call with a configurable multi-stage pipeline.

### Tree Diagram

```mermaid
graph TD
    subgraph subgraph_0 ["core/retrieval"]
        direction LR
        I["__init__.py"]
        AR["advanced_retriever.py"]
        QR["query_rewriter.py"]
        RR["reranker.py"]
    end;
    style subgraph_0 fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `retrieval` package centralises all retrieval logic so it can be used identically from `query_service.py` (RAG ask/stream) and `tools.py` (agent `search_documents` tool). It is designed as an opt-in enhancement: every stage can be enabled or disabled via environment variables, and the pipeline degrades gracefully when stages are disabled. The package exports four public classes via `__init__.py`:

- `QueryRewriter` — generates query variants
- `LLMReranker` — re-ranks with a single LLM call
- `CohereReranker` — re-ranks via the Cohere Rerank API
- `AdvancedRetriever` — orchestrates the full pipeline

The orchestrator builds an `AdvancedRetriever` instance in `_build_advanced_retriever()` and passes it to both `QueryService` and the agent tools via the global `orchestrator` reference.

---

## Pipeline Overview

```mermaid
flowchart LR
    A["retrieve(query, k, file_filter)"] --> B["_get_queries(query)"]
    B --> C{query_rewriting_enabled?}
    C -- Yes --> D["QueryRewriter.rewrite(query)\nreturns [original] + N variants"]
    C -- No --> E["[original query only]"]
    D --> F
    E --> F["For each query: _search_single(q, fetch_count)"]
    F --> G{hybrid_search_enabled?}
    G -- Yes --> H["vector_store.similarity_search(q, k, type=hybrid)\nfallback to pure vector on error"]
    G -- No --> I["vector_store.similarity_search(q, k)"]
    H --> J
    I --> J["_deduplicate(all_docs)\nkey = (file_hash, content[:100])"]
    J --> K{file_filter set?}
    K -- Yes --> L["_apply_file_filter(deduped, file_filter)\nmatches original_filename substring"]
    K -- No --> M
    L --> M{reranking_enabled and reranker set?}
    M -- Yes --> N["reranker.rerank(query, docs, top_k=effective_k)"]
    M -- No --> O["docs[:effective_k]"]
    N --> P["Return List[Document]"]
    O --> P
```

---

## `QueryRewriter`

### Class Diagram

```mermaid
classDiagram
    class QueryRewriter {
        -AzureChatOpenAI llm
        -int n_variants
        +rewrite(query: str) List[str]
        -_parse_variants(raw: str) List[str]
        +REWRITE_PROMPT: str
    }
```

### Description

`QueryRewriter` uses the fast (cheap) LLM to generate `n_variants` alternative phrasings of a user query. It returns `[original_query] + variants`, so the original query is always included. If the LLM call fails or the JSON output cannot be parsed, it falls back to returning `[original_query]` — the pipeline always gets at least one query to search with.

The prompt asks the LLM to return a JSON array of strings with no explanation. A regex fallback extracts the array if the JSON parser fails on leading/trailing text.

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `llm` | `AzureChatOpenAI` | — | Fast LLM instance (from `LLMProvider.get_llm("fast")`). |
| `n_variants` | `int` | `3` | Number of alternative queries to generate. Orchestrator uses `n_variants=3`. |

**Activation**: `RETRIEVAL_QUERY_REWRITING_ENABLED=true` in `.env`. Off by default.

---

## `LLMReranker` and `CohereReranker`

### Class Diagram

```mermaid
classDiagram
    class Reranker {
        <<Abstract>>
        +rerank(query: str, documents: List[Document], top_k: int) List[Document]
    }

    class LLMReranker {
        -AzureChatOpenAI llm
        +rerank(query: str, documents: List[Document], top_k: int) List[Document]
        +RERANK_PROMPT: str
    }

    class CohereReranker {
        -cohere.Client client
        -str model
        +rerank(query: str, documents: List[Document], top_k: int) List[Document]
    }

    Reranker <|-- LLMReranker
    Reranker <|-- CohereReranker
```

### LLMReranker

Sends all candidate documents (up to `RETRIEVAL_CANDIDATE_COUNT`) as numbered excerpts (first 300 chars each) in a single LLM prompt, asking for a JSON array of the top-K indices ordered by relevance. Falls back to returning `documents[:top_k]` on parse failure. No external API key required.

### CohereReranker

Calls the Cohere Rerank API (`cohere.Client.rerank()`). The `cohere` package is imported lazily inside `__init__()` so a missing package does not crash the module at import time. Falls back to `documents[:top_k]` on API failure. Requires `COHERE_API_KEY` in `.env`.

**Selection logic** (in `orchestrator._build_advanced_retriever()`):
- If `RETRIEVAL_RERANKING_ENABLED=true` AND `COHERE_API_KEY` is set → `CohereReranker`
- If `RETRIEVAL_RERANKING_ENABLED=true` AND no `COHERE_API_KEY` → `LLMReranker`
- If `RETRIEVAL_RERANKING_ENABLED=false` → no reranker, `AdvancedRetriever` skips the stage

| Env Var | Type | Default | Effect |
| :--- | :--- | :--- | :--- |
| `RETRIEVAL_RERANKING_ENABLED` | bool | `false` | Enables re-ranking stage. |
| `COHERE_API_KEY` | str | — | If set, enables `CohereReranker` over `LLMReranker`. |
| `COHERE_RERANK_MODEL` | str | `rerank-english-v3.0` | Cohere model identifier. |

---

## `AdvancedRetriever`

### Class Diagram

```mermaid
classDiagram
    class AdvancedRetriever {
        -AzureSearch vector_store
        -QueryRewriter query_rewriter
        -Reranker reranker
        -int candidate_count
        -int top_k
        -bool hybrid_search_enabled
        -bool query_rewriting_enabled
        -bool reranking_enabled
        +retrieve(query: str, k: int, file_filter: str) List[Document]
        -_get_queries(query: str) List[str]
        -_search_single(query: str, candidate_count: int) List[Document]
        -_deduplicate(docs: List[Document]) List[Document]
        -_apply_file_filter(docs: List[Document], file_filter: str) List[Document]
    }

    AdvancedRetriever --> QueryRewriter : optional
    AdvancedRetriever --> Reranker : optional
    AdvancedRetriever --> AzureSearch : always
```

### Key Parameters

| Parameter | Type | Default | Source |
| :--- | :--- | :--- | :--- |
| `candidate_count` | `int` | `50` | `RETRIEVAL_CANDIDATE_COUNT` env var |
| `top_k` | `int` | `5` | `RETRIEVAL_TOP_K` env var |
| `hybrid_search_enabled` | `bool` | `True` | `RETRIEVAL_HYBRID_SEARCH_ENABLED` env var |
| `query_rewriting_enabled` | `bool` | `False` | `RETRIEVAL_QUERY_REWRITING_ENABLED` env var |
| `reranking_enabled` | `bool` | `False` | `RETRIEVAL_RERANKING_ENABLED` env var |

### `retrieve()` Behaviour Details

- `effective_k = k if k is not None else self.top_k` — callers can override `top_k` per-call.
- `fetch_count = candidate_count if reranking_enabled else effective_k` — only fetches the larger candidate pool when re-ranking is enabled; otherwise fetches exactly `effective_k` for efficiency.
- Deduplication key: `(file_hash, page_content[:100])` — catches identical chunks returned by multiple query variants.
- `file_filter` is applied post-deduplication, pre-reranking. The agent's `search_documents` tool passes `file_filter` into `retrieve()` so filtering and deduplication happen inside the same call.

---

## Environment Variable Reference

| Variable | Type | Default | Effect |
| :--- | :--- | :--- | :--- |
| `RETRIEVAL_HYBRID_SEARCH_ENABLED` | `bool` | `true` | Use BM25+vector hybrid search (falls back to pure vector on error). |
| `RETRIEVAL_QUERY_REWRITING_ENABLED` | `bool` | `false` | Generate N query variants via fast LLM before searching. |
| `RETRIEVAL_RERANKING_ENABLED` | `bool` | `false` | Re-rank candidate pool before returning top-K. |
| `RETRIEVAL_CANDIDATE_COUNT` | `int` | `50` | Number of chunks to fetch when reranking is enabled. |
| `RETRIEVAL_TOP_K` | `int` | `5` | Final number of chunks returned to callers. |
| `COHERE_API_KEY` | `str` | — | Activates `CohereReranker`. Requires `cohere>=5.0.0` in `requirements.txt`. |
| `COHERE_RERANK_MODEL` | `str` | `rerank-english-v3.0` | Cohere model for re-ranking. |

---

## Related Documentation

- [Core Directory Map](./directory_map.md)
- [Orchestrator Logic](./logic_orchestrator.md) — how `_build_advanced_retriever()` wires everything together
- [QueryService Logic](./logic_query_service.md) — how `_retrieve()` uses `AdvancedRetriever`
- [Agent Deep Dive](./deep_dive_agent.md) — `search_documents` tool using `AdvancedRetriever`
- [Internal Dependencies](./internal_dependencies.md)

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
