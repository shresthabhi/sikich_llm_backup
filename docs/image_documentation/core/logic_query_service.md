[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Logic Diagram: QueryService

This diagram details the structure of the `QueryService` class, which is responsible for handling all user queries, both simple and agent-based.

```mermaid
classDiagram
    direction TB

    class QueryService {
        <<Service>>
        -AzureSearch vector_store
        -LLMProvider llm_provider
        -MetadataRepository metadata_repo
        -BlobRepository blob_repo
        -AdvancedRetriever advanced_retriever
        -RAGAgent _agent
        -object _orchestrator

        +ask(query) tuple
        +ask_agent(query, history) tuple
        +ask_stream(query) generator
        +ask_agent_stream(query, history) generator
        +get_document_view_url(file_hash, page, expiry_hours) str
        +set_orchestrator(orchestrator) void
        #_retrieve(query, k) List[Document]
        #_build_sources(docs) list
        #_get_orchestrator() object
    }

    class LLMProvider {
        <<Provider>>
        +get_llm(type) AzureChatOpenAI
    }

    class RAGAgent {
        <<Agent>>
        +invoke(query, history) tuple
    }

    class AdvancedRetriever {
        <<Retriever>>
        +retrieve(query, k, file_filter) List[Document]
    }

    QueryService --> RAGAgent : Creates lazily on first ask_agent call
    QueryService --> LLMProvider : Uses
    QueryService --> AdvancedRetriever : Optional; used by _retrieve()
```

### Class Description

The `QueryService` is the central point for all RAG (Retrieval-Augmented Generation) and search-related operations. It provides methods to answer questions using either a simple retrieval-then-generation pipeline or a more complex agentic workflow.

- **Dependencies**: Depends on the `vector_store` for fallback search, the `llm_provider` for generating text, the repositories for fetching metadata to enrich the results, and the optional `advanced_retriever` for the full retrieval pipeline.

- **`advanced_retriever` parameter**: Added in the 2026-02-18 session. Passed from the orchestrator. When present, `_retrieve()` delegates to `advanced_retriever.retrieve()`. When absent, `_retrieve()` falls back to `vector_store.similarity_search()`.

---

## `_retrieve()` — The Retrieval Abstraction

```python
def _retrieve(self, query: str, k: int = 5) -> List:
    if self.advanced_retriever:
        return self.advanced_retriever.retrieve(query, k=k)
    return self.vector_store.similarity_search(query, k=k)
```

This single helper decouples all retrieval logic from the `ask()` and `ask_stream()` methods. Both methods call `self._retrieve(query, k=5)` instead of directly calling `similarity_search()`. This means enabling hybrid search, query rewriting, or re-ranking requires no changes to `ask()` or `ask_stream()` — only the `AdvancedRetriever` configuration changes.

---

## `ask()` and `ask_stream()` — Updated QA Prompt

The QA prompt was updated from a generic assistant persona to a "senior consultant" persona that instructs the LLM to:
- Extract specific figures, names, dates, and obligations from context
- State clearly when the context does not contain the answer rather than speculating
- Cite sections or figures when present

```python
template = """You are a senior consultant at Sikich. Your role is to provide precise, structured answers
based only on the provided context. Extract specific figures, names, dates, and obligations.
If the context does not contain the answer, state this clearly — do not speculate.

Context:
{context}

Question: {question}

Answer (be specific, cite sections or figures when present):"""
```

This same template is used in both `ask()` and `ask_stream()`.

---

## Public Methods

- **`ask(query)`**: Standard RAG pipeline. Calls `_retrieve(query, k=5)`, builds context, invokes the smart LLM, builds sources. Returns `(answer, sources)`.
- **`ask_agent(query, history)`**: Invokes `RAGAgent`. Lazily initializes the agent on first call using the smart LLM and the orchestrator reference. Falls back to `ask()` if the agent fails.
- **`ask_stream(query)`**: Streaming RAG. Calls `_retrieve(query, k=5)`, then streams the LLM response token-by-token. Yields `(token, None)` for each token; final yield is `(None, sources)`.
- **`ask_agent_stream(query, history)`**: Runs the full agent synchronously via `ask_agent()`, then re-streams the final answer word-by-word with a 20ms sleep to force SSE flush. The agent's internal tool calls happen before streaming begins.
- **`get_document_view_url(file_hash, page, expiry_hours)`**: Generates a time-limited SAS URL for document viewing. Appends `#page=N` fragment for PDF files when `page` is specified.

## Internal Methods

- **`_build_sources(docs)`**: Converts raw `Document` objects from the retrieval step into clean dicts with `filename`, `page`, `snippet`, `file_hash`, `view_url`.
- **`set_orchestrator(orchestrator)`**: Called by the orchestrator after constructing `QueryService` to provide a back-reference for agent initialization. Avoids circular imports.

---

## Retrieval Flow

```mermaid
flowchart TD
    A["ask(query) / ask_stream(query)"] --> B["_retrieve(query, k=5)"]
    B --> C{advanced_retriever set?}
    C -- Yes --> D["advanced_retriever.retrieve(query, k=5)\nHybrid search + dedup + optional reranking"]
    C -- No --> E["vector_store.similarity_search(query, k=5)\nFallback pure vector search"]
    D --> F["Build context from docs"]
    E --> F
    F --> G["Format QA prompt with context + question"]
    G --> H["llm_provider.get_llm('smart').invoke(prompt)"]
    H --> I["_build_sources(docs)"]
    I --> J["Return (answer, sources)"]
```

---

## Related Documentation

- [Core Directory Map](./directory_map.md)
- [Orchestrator Logic](./logic_orchestrator.md) — how `advanced_retriever` is built and injected
- [Retrieval Deep Dive](./deep_dive_retrieval.md) — `AdvancedRetriever` internals
- [RAG Agent Logic](./logic_rag_agent.md) — agent internals invoked by `ask_agent()`
- [Chat Flow Use Case](../use-cases/chat_flow.md) — end-to-end chat request flow

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
