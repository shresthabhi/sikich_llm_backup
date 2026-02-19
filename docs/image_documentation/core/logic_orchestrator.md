[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Logic Diagram: EnhancedAzureRAGOrchestrator

This diagram details the structure of the main orchestrator class, which acts as the primary facade and initializer for the core application logic.

```mermaid
classDiagram
    direction LR

    class EnhancedAzureRAGOrchestrator {
        <<Facade>>
        +Settings settings
        +LLMProvider llm_provider
        +AzureSearch vector_store
        +SmartChunker text_splitter
        +SearchClient search_client
        +BlobServiceClient blob_service
        +AdvancedRetriever advanced_retriever
        +IngestService ingest_service
        +QueryService query_service
        +FileService file_service
        +ReprocessingService reprocessing_service
        +DocumentService document_service
        +GraphRepository graph_repo

        +__init__() void
        -_build_advanced_retriever() AdvancedRetriever
        +ingest_and_index(files, tags) dict
        +ask(query) tuple
        +ask_agent(query, history) tuple
        +delete_file(file_hash) bool
        +list_files(tags) list
        +update_file_tags(file_hash, tags) bool
        +search_files(...) dict
        +generate_document_url(file_hash) str
        +get_document_view_url(file_hash, page) str
        +bulk_delete_files(file_hashes) dict
        +bulk_tag_files(file_hashes, tags) dict
    }

    class IngestService { <<Service>> }
    class QueryService { <<Service>> }
    class FileService { <<Service>> }
    class ReprocessingService { <<Service>> }
    class DocumentService { <<Service>> }
    class AdvancedRetriever { <<Retrieval>> }
    class SmartChunker { <<Processing>> }
    class SearchClient { <<AzureSDK>> }

    EnhancedAzureRAGOrchestrator o-- IngestService : delegates to
    EnhancedAzureRAGOrchestrator o-- QueryService : delegates to
    EnhancedAzureRAGOrchestrator o-- FileService : delegates to
    EnhancedAzureRAGOrchestrator o-- ReprocessingService : delegates to
    EnhancedAzureRAGOrchestrator o-- DocumentService : delegates to
    EnhancedAzureRAGOrchestrator *-- AdvancedRetriever : builds & owns
    EnhancedAzureRAGOrchestrator *-- SmartChunker : builds as text_splitter
    EnhancedAzureRAGOrchestrator *-- SearchClient : builds as search_client
```

### Class Description

The `EnhancedAzureRAGOrchestrator` is the main entry point for the `core` layer. It follows the **Facade** design pattern.

---

## Initialization (`__init__`) — Composition Root

The orchestrator's `__init__` method is responsible for creating and wiring together the entire dependency graph. The initialization order matters:

```mermaid
flowchart TD
    A["__init__() starts"] --> B["Settings()"]
    B --> C["LLMProvider(settings)"]
    C --> D["AzureSearch vector_store"]
    D --> E["SmartChunker text_splitter\nchunk_size=1000, chunk_overlap=150"]
    E --> F["SearchClient (raw Azure SDK)\nfor chunk deletion by file_hash"]
    F --> G["BlobServiceClient"]
    G --> H["FileMetadataManager\nAzureTableMetadataRepository\nAzureBlobRepository"]
    H --> I["_build_advanced_retriever()\nreads settings, wires QueryRewriter + Reranker"]
    I --> J{settings.graph_enabled?}
    J -- Yes --> K["GraphRepository (Cosmos Gremlin)"]
    J -- No --> L["graph_repo = None"]
    K --> M
    L --> M["IngestService(metadata_repo, blob_repo, vector_store,\ntext_splitter, file_processor, dedup_service,\nllm_provider, graph_repo, search_client)"]
    M --> N["QueryService(vector_store, llm_provider,\nmetadata_repo, blob_repo, advanced_retriever)"]
    N --> O["query_service.set_orchestrator(self)"]
    O --> P["FileService(...)"]
    P --> Q["ReprocessingService(metadata_repo, ingest_service)"]
    Q --> R["DocumentService (with try/except)\nTemplateManager + DocumentGenerator"]
    R --> S["Initialization complete"]
```

---

## `_build_advanced_retriever()` — Private Helper

This private method reads retrieval settings and constructs the `AdvancedRetriever` with appropriate optional components:

```python
def _build_advanced_retriever(self) -> AdvancedRetriever:
    fast_llm = self.llm_provider.get_llm("fast")

    query_rewriter = (
        QueryRewriter(fast_llm, n_variants=3)
        if self.settings.retrieval_query_rewriting_enabled
        else None
    )

    reranker = None
    if self.settings.retrieval_reranking_enabled:
        if self.settings.cohere_enabled:
            reranker = CohereReranker(settings.cohere_api_key, settings.cohere_rerank_model)
        else:
            reranker = LLMReranker(fast_llm)

    return AdvancedRetriever(
        vector_store=self.vector_store,
        query_rewriter=query_rewriter,
        reranker=reranker,
        candidate_count=settings.retrieval_candidate_count,
        top_k=settings.retrieval_top_k,
        hybrid_search_enabled=settings.retrieval_hybrid_search_enabled,
        query_rewriting_enabled=settings.retrieval_query_rewriting_enabled,
        reranking_enabled=settings.retrieval_reranking_enabled,
    )
```

The built `AdvancedRetriever` is stored as `self.advanced_retriever` and passed to `QueryService`. The agent's `search_documents` tool accesses it via the global `orchestrator` reference in `tools.py`.

---

## Key Changes from Previous Version

| Component | Before | After |
| :--- | :--- | :--- |
| `self.text_splitter` | `RecursiveCharacterTextSplitter` | `SmartChunker` |
| `self.search_client` | Not present | `azure.search.documents.SearchClient` — passed to `IngestService` for chunk deletion |
| `self.advanced_retriever` | Not present | `AdvancedRetriever` — built by `_build_advanced_retriever()`, passed to `QueryService` |
| `IngestService` init args | No `search_client` | `search_client=self.search_client` added |
| `QueryService` init args | No `advanced_retriever` | `advanced_retriever=self.advanced_retriever` added |

---

## Facade Methods

Each public method is a thin pass-through that delegates to a service. For example:

```python
def ask(self, query: str) -> Tuple[str, List[Dict]]:
    return self.query_service.ask(query)
```

This hides internal complexity and dependencies from the API layer, which only ever holds a single `orchestrator` reference.

---

## Related Documentation

- [Core Directory Map](./directory_map.md)
- [Retrieval Deep Dive](./deep_dive_retrieval.md) — `_build_advanced_retriever()` details
- [IngestService Logic](./logic_ingest_service.md) — how `search_client` and `SmartChunker` are used
- [QueryService Logic](./logic_query_service.md) — how `advanced_retriever` is used via `_retrieve()`
- [Config Deep Dive](./deep_dive_config.md) — settings consumed during init

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
