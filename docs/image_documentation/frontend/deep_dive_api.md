[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Deep Dive: `api`

This document provides a detailed breakdown of the `frontend/src/api` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph src/api
        direction LR
        C["client.ts"]
        D["documents.ts"]
        Q["query.ts"]
        T["templates.ts"]
    end
    style src/api fill:#d1e8ff,stroke:#333
```

### Architectural Role

The `api` directory serves as the **Data Access Layer** for the frontend application. Its sole purpose is to abstract all HTTP communication with the backend. It provides a clean set of typed functions, each corresponding to a specific backend endpoint. This centralizes all network request logic — if the backend API changes, updates only need to be made here, not throughout the component tree or hooks. It acts as a bridge between the frontend's business logic (in hooks) and the external backend service.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`client.ts`** | Contains a generic `apiFetch` function serving as the foundation for all non-streaming API calls. Wraps the native `fetch` API with base URL configuration, default headers, and standardized error handling for non-2xx responses. |
| **`documents.ts`** | Exports functions for every document-related endpoint. Includes `searchDocuments`, `uploadDocuments` (non-streaming), `deleteDocument`, `bulkDeleteDocuments`, `bulkTagDocuments`, and the new **`uploadDocumentsStream()`** (SSE streaming). |
| **`query.ts`** | Contains functions for the RAG query endpoints. Crucially includes **`streamQuery()`** with `AbortSignal` support for stream cancellation. |
| **`templates.ts`** | Contains functions for interacting with the document generation template endpoints, such as `listTemplates`. |

---

## `uploadDocumentsStream()` — SSE Upload Function (NEW)

Added in the 2026-02-18 session. Mirrors the architecture of `streamQuery()` from `query.ts`.

### Function Signature

```typescript
function uploadDocumentsStream(
    files: File[],
    tags: string | undefined,
    handlers: UploadEventHandler,
): Promise<void>
```

### `UploadEventHandler` Interface

```typescript
interface UploadEventHandler {
    onStart(total: number): void;
    onFileStart(index: number, total: number, name: string): void;
    onStepStart(name: string, step: string, label: string): void;
    onStepDone(name: string, step: string, output: string): void;
    onFileDone(name: string, status: string, chunks?: number, reason?: string, error?: string): void;
    onSummary(processed: number, skipped: number, failed: number): void;
}
```

### Implementation Pattern

`uploadDocumentsStream()` follows the same SSE consumption pattern as `streamQuery()`:

```
fetch(POST /api/documents/upload/stream, multipart/form-data)
→ response.body (ReadableStream)
→ TextDecoder (UTF-8)
→ buffer string, split on "\n"
→ for each line starting with "data: ":
    if "[DONE]" → return
    else → JSON.parse(line[6:])
    → dispatch to matching handler based on parsed event type
    → silently skip malformed lines
```

The function sends a `multipart/form-data` request (not JSON) with `FormData` containing all file blobs and an optional `tags` field.

### Event Dispatching

Each parsed SSE event's `type` field is matched to a handler:

| Event `type` | Handler called |
| :--- | :--- |
| `start` | `onStart(event.total)` |
| `file_start` | `onFileStart(event.index, event.total, event.name)` |
| `step_start` | `onStepStart(event.name, event.step, event.label)` |
| `step_done` | `onStepDone(event.name, event.step, event.output)` |
| `file_done` | `onFileDone(event.name, event.status, event.chunks, event.reason, event.error)` |
| `summary` | `onSummary(event.processed, event.skipped, event.failed)` |
| `heartbeat` | _(silently ignored)_ |

---

## `streamQuery()` — Updated with `AbortSignal` (NEW)

The existing `streamQuery()` function was updated to accept an optional `signal` parameter for stream cancellation.

### Updated Signature

```typescript
function streamQuery(
    query: string,
    history: Message[],
    agentMode: boolean,
    onToken: (token: string) => void,
    onSources: (sources: Source[]) => void,
    signal?: AbortSignal,  // NEW — 6th parameter
): Promise<void>
```

The `signal` is passed directly into the `fetch()` options object:

```typescript
const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, history, agent_mode: agentMode }),
    signal,  // When signalled, browser throws DOMException(name="AbortError")
});
```

When the `AbortController.abort()` is called from `chatStore.abortStream()`, the browser immediately throws an `AbortError`. This propagates up to the `useAsk` hook's `catch` block, which checks `err.name === "AbortError"` and returns silently.

---

## Related Documentation

- [Frontend Directory Map](./directory_map.md)
- [Hooks Deep Dive](./deep_dive_hooks.md) — `useUploadStream` and `useAsk` that call these functions
- [Types Deep Dive](./deep_dive_types.md) — `UploadEventHandler`, `UploadSessionState`, and other TypeScript types
- [Stores Deep Dive](./deep_dive_stores.md) — `abortController` in `chatStore` that provides the `AbortSignal`
- [File Upload Flow](../../use-cases/file_upload_flow.md)

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
