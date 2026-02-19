[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `config`

This document provides a detailed breakdown of the `core/config` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph core/config
        direction LR
        S["settings.py"]
    end
    style core/config fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `config` directory serves as the centralized point for application configuration. Its role is to externalize all environment-specific variables and settings (like API keys, endpoints, and feature flags) from the application code. By using a plain class with `os.getenv()` calls and a `_validate()` method, it provides automatic validation, type casting, and sensible defaults, ensuring that the application starts in a known, valid state. This makes the application portable and easy to configure for different environments without code changes.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`settings.py`** | Defines the `Settings` class. Each attribute reads from the system environment or `.env` file via `os.getenv()`. The `_validate()` method checks that all required variables are present and raises `ValueError` with a helpful message if any are missing. Computed boolean properties (`graph_enabled`, `cohere_enabled`) gate optional features cleanly. |

---

## `Settings` Class — Full Reference

### Computed Properties

| Property | Logic | Purpose |
| :--- | :--- | :--- |
| `graph_enabled` | `bool(cosmos_gremlin_endpoint and cosmos_gremlin_key)` | True when Cosmos Gremlin endpoint and key are both configured. Gates all graph functionality. |
| `cohere_enabled` | `bool(cohere_api_key)` | True when a Cohere API key is configured. Switches reranker from `LLMReranker` to `CohereReranker`. |

### Azure OpenAI Settings

| Setting | Env Var | Default | Required |
| :--- | :--- | :--- | :--- |
| `azure_openai_endpoint` | `AZURE_OPENAI_ENDPOINT` | — | Yes |
| `azure_openai_api_key` | `AZURE_OPENAI_API_KEY` | — | Yes |
| `azure_openai_chat_deployment_smart` | `AZURE_OPENAI_CHAT_DEPLOYMENT_SMART` | `"gpt-4"` | Yes |
| `azure_openai_chat_deployment_fast` | `AZURE_OPENAI_CHAT_DEPLOYMENT_FAST` | `"gpt-35-turbo"` | Yes |
| `azure_openai_embedding_deployment` | `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | — | Yes |
| `azure_openai_api_version` | _(hardcoded)_ | `"2024-02-01"` | N/A |

### Azure AI Search Settings

| Setting | Env Var | Default | Required |
| :--- | :--- | :--- | :--- |
| `azure_search_endpoint` | `AZURE_SEARCH_ENDPOINT` | — | Yes |
| `azure_search_key` | `AZURE_SEARCH_KEY` | — | Yes |
| `azure_search_index_name` | `AZURE_SEARCH_INDEX_NAME` | — | Yes |

### Azure Storage Settings

| Setting | Env Var | Default | Required |
| :--- | :--- | :--- | :--- |
| `azure_storage_connection_string` | `AZURE_STORAGE_CONNECTION_STRING` | — | Yes |
| `azure_storage_container` | `AZURE_STORAGE_CONTAINER` | `"landing"` | No |
| `azure_metadata_table_name` | `AZURE_METADATA_TABLE_NAME` | `"file_metadata"` | No |

### Text Processing Settings

| Setting | Type | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `chunk_size` | `int` | `1000` | Max character size per chunk (used by `SmartChunker`). |
| `chunk_overlap` | `int` | `150` | Overlap between consecutive chunks. |
| `llm_temperature` | `int` | `0` | LLM temperature (deterministic). |

### Azure Cosmos DB Gremlin (Optional Graph)

| Setting | Env Var | Default | Required |
| :--- | :--- | :--- | :--- |
| `cosmos_gremlin_endpoint` | `COSMOS_GREMLIN_ENDPOINT` | — | No (graph disabled if absent) |
| `cosmos_gremlin_key` | `COSMOS_GREMLIN_KEY` | — | No (graph disabled if absent) |
| `cosmos_gremlin_database` | `COSMOS_GREMLIN_DATABASE` | `"sikich-graph-db"` | No |
| `cosmos_gremlin_graph` | `COSMOS_GREMLIN_GRAPH` | `"documents"` | No |

### Advanced Retrieval Settings (NEW)

These 7 settings were added to support the `core/retrieval` pipeline. All are optional with sensible defaults.

| Setting | Env Var | Type | Default | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `retrieval_query_rewriting_enabled` | `RETRIEVAL_QUERY_REWRITING_ENABLED` | `bool` | `False` | Enable LLM-based multi-query expansion via `QueryRewriter`. |
| `retrieval_hybrid_search_enabled` | `RETRIEVAL_HYBRID_SEARCH_ENABLED` | `bool` | `True` | Enable BM25+vector hybrid search (falls back to pure vector on error). |
| `retrieval_reranking_enabled` | `RETRIEVAL_RERANKING_ENABLED` | `bool` | `False` | Enable re-ranking of candidate pool before returning top-K. |
| `retrieval_candidate_count` | `RETRIEVAL_CANDIDATE_COUNT` | `int` | `50` | Number of chunks to fetch when reranking is enabled. |
| `retrieval_top_k` | `RETRIEVAL_TOP_K` | `int` | `5` | Final number of chunks returned to callers. |
| `cohere_api_key` | `COHERE_API_KEY` | `str` | `None` | If set, uses `CohereReranker` instead of `LLMReranker`. |
| `cohere_rerank_model` | `COHERE_RERANK_MODEL` | `str` | `"rerank-english-v3.0"` | Cohere model for re-ranking. |

### Logging Settings

| Setting | Env Var | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `log_level` | `SIKICH_LOG_LEVEL` | `"INFO"` | Log verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |

### Utility Methods

| Method | Returns | Purpose |
| :--- | :--- | :--- |
| `get_storage_account_credentials()` | `tuple[str, str]` | Parses `AccountName=` and `AccountKey=` segments from the connection string. Used for SAS URL generation. |

---

## Related Documentation

- [Core Directory Map](./directory_map.md)
- [Orchestrator Logic](./logic_orchestrator.md) — how settings are consumed during initialization
- [Retrieval Deep Dive](./deep_dive_retrieval.md) — details on the retrieval pipeline each setting controls

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
