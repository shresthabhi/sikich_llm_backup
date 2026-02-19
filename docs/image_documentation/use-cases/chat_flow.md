[< Back to Documentation Hub](../../documentation_guide.md)
***

# Sequence Diagram: Chat Flow (Simple RAG and Agent Mode)

This document traces the full end-to-end chat pipeline for both supported query modes. The system supports two distinct paths selected by the `agentMode` toggle in `chatStore`:

- **Simple RAG** (`/api/query/stream`): retrieves relevant chunks with `AdvancedRetriever`, builds a prompt, streams tokens directly from `AzureChatOpenAI.stream()`.
- **Agent Mode** (`/api/query/agent/stream`): runs the full LangGraph `RAGAgent` (up to 5 tool-call iterations), then streams the completed answer word-by-word for a responsive feel.

Both modes share the same frontend machinery (`useAsk`, `chatStore`, `streamQuery`) and the same SSE event format. Both support in-flight stream cancellation via `AbortController`.

---

## Diagram A — Simple RAG Flow (`/api/query/stream`)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px'}}}%%
sequenceDiagram
    actor User
    participant CP as ChatPage
    participant UA as useAsk (hook)
    participant CS as chatStore (Zustand)
    participant SQ as streamQuery (api/query.ts)
    participant API as FastAPI /query/stream
    participant QS as QueryService
    participant AR as AdvancedRetriever
    participant AIS as Azure AI Search
    participant LLM as Azure OpenAI

    User->>CP: Types message, presses Send
    CP->>UA: ask.mutate(question)

    activate UA
    Note over UA,CS: onMutate fires first
    UA->>CS: addUserMessage(question)
    UA->>CS: setLoading(true)

    UA->>UA: new AbortController() → ctrl
    UA->>CS: setAbortController(ctrl)
    UA->>UA: Build chatHistory (last 10 messages from CS)
    UA->>CS: startStreamingMessage() → msgId

    UA->>SQ: streamQuery(req, agentMode=false, onToken, onSources, onError, ctrl.signal)
    activate SQ

    SQ->>API: POST /api/query/stream {question, chat_history} + AbortSignal
    activate API

    API->>QS: ask_stream(question)
    activate QS

    QS->>AR: _retrieve(query, k=5)
    activate AR
    AR->>AIS: hybrid search (BM25 + vector, candidate_count=50)
    AIS-->>AR: candidate documents
    AR->>AR: _deduplicate by (file_hash, content[:100])
    opt reranking_enabled
        AR->>AR: reranker.rerank(query, deduped, top_k=5)
    end
    AR-->>QS: top-5 Document chunks
    deactivate AR

    QS->>QS: Build RAG prompt (context + question)
    QS->>LLM: llm.stream(formatted_prompt) [smart model]
    activate LLM

    loop For each token chunk from LLM
        LLM-->>QS: chunk.content
        QS-->>API: yield (token, None)
        API-->>SQ: data: {"token": "..."}
        SQ->>CS: appendToken(msgId, token)
        CS-->>CP: re-render streaming bubble
    end

    LLM-->>QS: stream complete
    deactivate LLM

    QS->>QS: _build_sources(docs) → SAS URLs
    QS-->>API: yield (None, sources)
    deactivate QS
    API-->>SQ: data: {"sources": [...]}
    API-->>SQ: data: [DONE]
    deactivate API

    SQ->>CS: finalizeStream(msgId, sources)
    deactivate SQ

    Note over UA,CS: onSettled fires
    UA->>CS: setLoading(false)
    UA->>CS: setAbortController(null)
    deactivate UA

    CP-->>User: Complete answer with source cards

    rect rgb(240, 240, 255)
        Note over User,CS: -- Abort path (dashed) --
        User-->>CP: Presses Escape (while isLoading=true)
        CP-->>CS: abortStream()
        CS-->>CS: abortController.abort(), set null
        SQ-->>UA: fetch rejects with AbortError
        UA-->>UA: catch: err.name==="AbortError" → return silently
        Note over UA,CS: onSettled still fires → setLoading(false), setAbortController(null)
    end
```

### Simple RAG Workflow — Step by Step

1. **User input**: The user types a question and submits. `ChatPage` calls `ask.mutate(question)`.
2. **`onMutate`**: Before the async work begins, `useAsk` adds the user message to `chatStore` and sets `isLoading = true`.
3. **AbortController setup**: A fresh `AbortController` is created for this mutation and stored in `chatStore`. This controller is nulled out in `onSettled` regardless of outcome.
4. **Chat history**: `useAsk` slices the last 10 messages from `chatStore` and includes them in the `QueryRequest` body as `chat_history`.
5. **Streaming assistant bubble**: `startStreamingMessage()` inserts an empty assistant message into `chatStore` and returns a stable `msgId` used to route incoming tokens.
6. **`streamQuery`**: Opens a `fetch` `POST` request to `/api/query/stream` with the `AbortSignal` attached. The response body is read as a `ReadableStream` and decoded line-by-line.
7. **`QueryService.ask_stream`**: Calls `_retrieve(query, k=5)` which delegates to `AdvancedRetriever`. With `hybrid_search_enabled=true` (default), Azure AI Search returns BM25 + vector-scored candidates, which are deduplicated and optionally re-ranked before the top-5 are returned.
8. **Token streaming**: `llm.stream()` yields tokens one at a time. Each token is immediately yielded as `data: {"token": "..."}` SSE event. The frontend appends each token to the live message bubble via `appendToken`.
9. **Sources**: After the token stream ends, `_build_sources()` generates SAS view URLs for each retrieved document chunk. The sources are yielded as `data: {"sources": [...]}` and finalized via `finalizeStream`.
10. **`[DONE]`**: The generator yields the terminal `data: [DONE]` event and `streamQuery` returns.
11. **Cleanup**: `onSettled` sets `isLoading = false` and clears `abortController`.

---

## Diagram B — Agent Mode Flow (`/api/query/agent/stream`)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px'}}}%%
sequenceDiagram
    actor User
    participant CP as ChatPage
    participant UA as useAsk (hook)
    participant CS as chatStore (Zustand)
    participant SQ as streamQuery (api/query.ts)
    participant API as FastAPI /query/agent/stream
    participant QS as QueryService
    participant RA as RAGAgent (LangGraph)
    participant TN as ToolNode (LangGraph)
    participant Tools as Agent Tools (tools.py)
    participant AR as AdvancedRetriever
    participant LLM as Azure OpenAI

    User->>CP: Types message, presses Send
    CP->>UA: ask.mutate(question)

    activate UA
    UA->>CS: addUserMessage(question)
    UA->>CS: setLoading(true)
    UA->>UA: new AbortController() → ctrl
    UA->>CS: setAbortController(ctrl)
    UA->>UA: Build chatHistory (last 10 messages)
    UA->>CS: startStreamingMessage() → msgId

    UA->>SQ: streamQuery(req, agentMode=true, onToken, onSources, onError, ctrl.signal)
    activate SQ
    SQ->>API: POST /api/query/agent/stream {question, chat_history} + AbortSignal
    activate API

    API->>QS: ask_agent_stream(question, chat_history)
    activate QS
    QS->>QS: ask_agent(question, chat_history)
    activate RA

    Note over RA: Lazy init on first call:\nnew RAGAgent(smart_llm, orchestrator)
    RA->>RA: Build initial AgentState:\n  messages=[history + HumanMessage(query)]\n  tool_calls_count=0

    loop LangGraph loop (max 5 tool calls)
        RA->>LLM: _agent_node: llm_with_tools.invoke(messages)\n[SystemMessage + history + query]
        LLM-->>RA: AIMessage (with or without tool_calls)

        alt has tool_calls AND tool_calls_count < MAX_TOOL_CALLS
            RA->>TN: _should_continue → "continue"
            activate TN
            TN->>Tools: Execute each tool call
            activate Tools

            opt search_documents called
                Tools->>AR: advanced_retriever.retrieve(query, k)
                AR-->>Tools: Document chunks
            end
            opt list_files / get_file_info called
                Tools->>Tools: FileService / MetadataRepository
            end
            opt extract_document_structure called
                Tools->>Tools: SearchClient scan by file_hash
            end
            opt extract_sow_variables called
                Tools->>AR: Retrieve chunks for focus_area
                AR-->>Tools: Relevant chunks
                Tools->>LLM: Extract variables via LLM
                LLM-->>Tools: Structured variables
            end

            Tools-->>TN: ToolMessage results
            deactivate Tools
            TN-->>RA: Updated state (tool_calls_count++)
            deactivate TN
        else no tool_calls OR limit reached
            RA->>RA: _should_continue → "end"
            Note over RA: Exit loop → proceed to response extraction
        end
    end

    RA->>RA: _extract_response(final_state):\n  answer = last AIMessage.content\n  sources = parsed from ToolMessages\n  deduplicated by (file_hash, page)
    RA-->>QS: (answer, sources)
    deactivate RA

    Note over QS: Stream answer word-by-word\n(20ms delay between words)
    loop For each word in answer
        QS-->>API: yield (word_token, None)
        API-->>SQ: data: {"token": "..."}
        SQ->>CS: appendToken(msgId, token)
        CS-->>CP: re-render streaming bubble
    end

    QS-->>API: yield (None, sources)
    deactivate QS
    API-->>SQ: data: {"sources": [...]}
    API-->>SQ: data: [DONE]
    deactivate API

    SQ->>CS: finalizeStream(msgId, sources)
    deactivate SQ

    UA->>CS: setLoading(false)
    UA->>CS: setAbortController(null)
    deactivate UA

    CP-->>User: Complete answer with source cards

    rect rgb(240, 240, 255)
        Note over User,CS: -- Abort path (dashed) --
        User-->>CP: Presses Escape (while isLoading=true)
        CP-->>CS: abortStream()
        CS-->>CS: abortController.abort(), set null
        SQ-->>UA: fetch rejects with AbortError
        UA-->>UA: catch: err.name==="AbortError" → return silently
    end
```

### Agent Mode Workflow — Step by Step

1. **Setup** (identical to Simple RAG): `useAsk` creates an `AbortController`, stores it in `chatStore`, slices the last 10 messages as `chat_history`, and inserts an empty streaming bubble.
2. **Route**: `streamQuery` resolves the endpoint to `/api/query/agent/stream` because `agentMode = true`.
3. **`ask_agent_stream`**: The FastAPI route calls `QueryService.ask_agent_stream()`, which first calls `ask_agent()` synchronously — the full LangGraph loop runs to completion before any tokens are streamed.
4. **`RAGAgent.invoke`**: The agent is lazily initialized on the first call with the `smart` LLM and a reference to the orchestrator. Chat history is converted from `{role, content}` dicts to LangChain `HumanMessage`/`AIMessage` objects. The current query is appended as the final `HumanMessage`.
5. **LangGraph loop**: The `StateGraph` alternates between `_agent_node` (LLM decides what to do) and `ToolNode` (executes tool calls). The loop runs until the LLM produces an `AIMessage` with no `tool_calls`, or `tool_calls_count` reaches `MAX_TOOL_CALLS = 5`.
6. **Tool execution**: `ToolNode` executes all tool calls in the latest `AIMessage`. Results come back as `ToolMessage` objects appended to state. Key tools that use `AdvancedRetriever`: `search_documents` (direct `advanced_retriever.retrieve()` call), `extract_sow_variables` (retrieves chunks then calls LLM for extraction).
7. **Response extraction**: `_extract_response` scans the final state for the last `AIMessage` with non-empty content (the answer) and parses `ToolMessage` results for source metadata (filename, page, snippet, file_hash, view_url). Sources are deduplicated by `(file_hash, page)`.
8. **Simulated token stream**: Unlike Simple RAG which streams directly from the LLM, agent mode splits the completed answer on spaces and yields one word at a time with a 20ms sleep between words. This creates the streaming appearance in the UI without buffering the entire response.
9. **Sources and completion**: After all words are streamed, sources are yielded, followed by `[DONE]`.

---

## Stream Abort

Stream cancellation is wired at the HTTP level via the Fetch API's `AbortSignal`. The architecture ensures abort is always clean and silent.

### AbortController Lifecycle

```
useAsk.mutationFn:
  new AbortController() → stored in chatStore via setAbortController(ctrl)
  streamQuery(..., ctrl.signal) → fetch POST with signal attached

useAsk.onSettled (always runs):
  setAbortController(null)    ← clears controller after any outcome
```

The controller is per-mutation: every new question gets a fresh `AbortController`. There is never stale state from a previous stream.

### Abort Triggers

| Trigger | Code Path | Guard |
| : --- | : --- | : --- |
| Escape key | `useEffect` in `ChatPage` → `window.addEventListener("keydown", ...)` → `abortStream()` | `isLoading === true` |
| New Chat button | `clearMessages()` in `chatStore` → calls `abortStream()` first, then clears `messages` | None — always aborts first |

`abortStream()` implementation in `chatStore`:
```typescript
abortStream: () =>
  set((s) => {
    s.abortController?.abort();
    return { abortController: null };
  }),
```

`clearMessages()` always sequences the abort before clearing:
```typescript
clearMessages: () => {
  get().abortStream();         // cancel any in-flight fetch
  set({ messages: [] });       // then clear the chat
},
```

### Result of Abort

When `AbortController.abort()` is called, the `fetch()` call inside `streamQuery` rejects with an `AbortError`. The `catch` block in `useAsk.mutationFn` inspects the error name:

```typescript
catch (err) {
  if (err instanceof Error && err.name === "AbortError") return;  // silent
  appendToken(msgId, `Error: ${err.message}`);                    // real errors shown
}
```

The result: no error toast, no error appended to the message. The partial streamed text already written to `chatStore` remains visible in the bubble.

---

## Advanced Retrieval Pipeline

Both RAG modes ultimately reach `QueryService._retrieve()`, which wraps `AdvancedRetriever`. The pipeline is designed to degrade gracefully when stages are disabled.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px'}}}%%
flowchart LR
    classDef enabled fill:#22C55E,stroke:#15803D,color:#fff
    classDef optional fill:#F97316,stroke:#C2410C,color:#fff
    classDef always fill:#3B82F6,stroke:#1D4ED8,color:#fff

    Q["User Query"]:::always

    subgraph QR["Stage 1: Query Rewriting (off by default)"]
        QRW["QueryRewriter\n.rewrite(query)\n→ N variant queries"]:::optional
    end

    subgraph HS["Stage 2: Hybrid Search (on by default)"]
        direction TB
        BM25["Azure AI Search\nBM25 keyword score"]:::enabled
        VEC["Azure AI Search\nvector cosine score"]:::enabled
        BM25 --- VEC
    end

    subgraph DD["Stage 3: Deduplication (always)"]
        DEDUP["deduplicate by\n(file_hash, content[:100])"]:::always
    end

    subgraph RR["Stage 4: Reranking (off by default)"]
        RNK["LLMReranker\nor CohereReranker\n→ top-K"]:::optional
    end

    TOPK["Top-K chunks\n(default k=5)"]:::always

    Q --> QR
    QR -->|"[if enabled] N queries\n[if disabled] 1 query"| HS
    HS -->|"candidate pool\n(default 50 when reranking on\nelse k docs)"| DD
    DD -->|"deduped docs"| RR
    RR -->|"[if enabled] re-ranked\n[if disabled] truncate to k"| TOPK
```

| Stage | Default | Env Var Toggle | Behaviour when disabled |
| : --- | : --- | : --- | : --- |
| Query rewriting | **OFF** | `RETRIEVAL_QUERY_REWRITING_ENABLED=true` | Single original query used |
| Hybrid search | **ON** | `RETRIEVAL_HYBRID_SEARCH_ENABLED=false` | Falls back to pure vector `similarity_search` |
| Deduplication | always on | — | Deduplicates by `(file_hash, content[:100])` across all query variants |
| Reranking | **OFF** | `RETRIEVAL_RERANKING_ENABLED=true` | Top-K truncation by search score order |
| Candidate count | 50 | `RETRIEVAL_CANDIDATE_COUNT=N` | Only relevant when reranking is on |
| Final top-K | 5 | `RETRIEVAL_TOP_K=N` | Applies after reranking or truncation |

When reranking is **off**, `fetch_count = effective_k` (not `candidate_count`), so Azure AI Search is only asked for the final K documents directly. When reranking is **on**, `fetch_count = candidate_count` (default 50) so the reranker has a wider pool to choose from.

The fallback chain in `QueryService._retrieve()`:
```python
def _retrieve(self, query: str, k: int = 5) -> List:
    if self.advanced_retriever:
        return self.advanced_retriever.retrieve(query, k=k)
    return self.vector_store.similarity_search(query, k=k)  # fallback if not wired
```

---

## SSE Event Format

Both endpoints share a common event format consumed by `streamQuery` in `api/query.ts`:

| Event data | When yielded | Frontend action |
| : --- | : --- | : --- |
| `{"token": "word "}` | Each token/word during streaming | `appendToken(msgId, token)` |
| `{"sources": [...]}` | After stream completes | `finalizeStream(msgId, sources)` |
| `{"error": "msg"}` | On exception in generator | `appendToken(msgId, "\n\nError: msg")` |
| `[DONE]` | Terminal event | `streamQuery` returns |

SSE response headers set by FastAPI:
```python
_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",   # disables nginx proxy buffering
    "Connection": "keep-alive",
}
```

The `streamQuery` function buffers incomplete lines in a `buffer` variable and only processes complete `data: ...` lines, making it resilient to TCP packet fragmentation.

---

## Key Architectural Difference: Simple RAG vs Agent Mode

| Aspect | Simple RAG | Agent Mode |
| : --- | : --- | : --- |
| Endpoint | `POST /api/query/stream` | `POST /api/query/agent/stream` |
| Core method | `ask_stream()` | `ask_agent_stream()` → `ask_agent()` |
| Token source | `llm.stream()` — true LLM streaming | Agent runs sync; answer split on spaces with 20ms delay |
| Retrieval | `_retrieve()` → `AdvancedRetriever` | Agent tool `search_documents` → `AdvancedRetriever` |
| Chat history | Not used in `ask_stream` | Last 10 messages passed to `RAGAgent.invoke` |
| Tool calls | None | Up to 5 iterations of 14 available tools |
| Source extraction | `_build_sources(docs)` from retrieved chunks | `_extract_response` parses ToolMessage results |
| Fallback | Yields error string | Falls back to `ask()` on agent failure |

---

## Related Documentation

- [Core: Query Service Logic](../core/logic_query_service.md) — `ask_stream`, `ask_agent_stream`, `_retrieve`, `_build_sources`
- [Core: RAG Agent Logic](../core/logic_rag_agent.md) — LangGraph `StateGraph`, `_agent_node`, `_should_continue`, `_extract_response`
- [Core: Advanced Retrieval Deep Dive](../core/deep_dive_retrieval.md) — `AdvancedRetriever`, `QueryRewriter`, `LLMReranker`, `CohereReranker`
- [Core: Agent Deep Dive](../core/deep_dive_agent.md) — `AgentState`, all 14 tools, `MAX_TOOL_CALLS`
- [Frontend: Chat Stores](../frontend/deep_dive_stores.md) — `chatStore` actions, `abortController` lifecycle
- [Frontend: useAsk Hook Logic](../frontend/logic_use_ask.md) — `useAsk`, `mutationFn`, `onMutate`, `onSettled`
- [API: Query Stream Logic](../api/logic_query_stream.md) — SSE endpoint implementation, `event_generator`

***
[< Back to Documentation Hub](../../documentation_guide.md)
