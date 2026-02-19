[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Deep Dive: `hooks`

This document provides a detailed breakdown of the `frontend/src/hooks` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph src/hooks
        direction LR
        UD["useDocuments.ts"]
        UQ["useQuery.ts"]
        UT["useTemplates.ts"]
    end
    style src/hooks fill:#d1e8ff,stroke:#333
```

### Architectural Role

The `hooks` directory is the **Logic Layer** of the frontend application. Custom React hooks encapsulate all the business logic, state management, and data-fetching for a given feature. This separates the "how" from the "what": components know what they need to display and call hooks to get data, without needing to know how it is fetched, cached, or updated. This makes components cleaner and business logic reusable and testable in isolation.

---

## `useQuery.ts` — `useAsk` Hook

The `useAsk` hook manages sending chat messages and consuming the SSE stream. It was updated in the 2026-02-19 session to add `AbortController` plumbing for stream cancellation.

### Logic Flow

```mermaid
flowchart TD
    A["useAsk() hook returns mutation"] --> B["User calls mutation.mutate(payload)"]
    B --> C["mutationFn starts"]
    C --> D["new AbortController()\nsetAbortController(ctrl)"]
    D --> E["addUserMessage(query)"]
    E --> F["streamQuery(query, history, agentMode, ..., ctrl.signal)"]
    F --> G["fetch → ReadableStream → parse SSE events"]
    G --> H{token event?}
    H -- Yes --> I["appendToken(token)"]
    H --> J{sources event?}
    J -- Yes --> K["finalizeStream(sources)"]
    J --> L{AbortError?}
    L -- Yes --> M["return early — no toast, partial message stays"]
    L --> N{other error?}
    N -- Yes --> O["show error toast"]
    K --> P["onSettled: setAbortController(null)"]
    M --> P
    O --> P
```

### `AbortController` Integration (NEW)

At the top of `mutationFn`:
```typescript
const ctrl = new AbortController();
setAbortController(ctrl);
```

`ctrl.signal` is passed to `streamQuery()` as its 6th argument. When `abortStream()` is called (via "New Chat" or Escape key), the browser throws a `DOMException` with `name === "AbortError"` on the in-flight `fetch`, which propagates to the `catch` block. The catch block checks for `AbortError` and returns early silently — no error toast is shown and the partial message stays in the chat.

In `onSettled` (fires after both success and any error):
```typescript
setAbortController(null);
```

---

## `useDocuments.ts` — `useUploadStream` Hook (NEW)

`useUploadStream` is a new hook added in the 2026-02-18 session. It replaces the old `useUploadDocuments` (which used a plain `useMutation`) for the streaming upload use case.

### Returned Interface

```typescript
interface UseUploadStreamReturn {
    start(files: File[], tags?: string): void;
    isStreaming: boolean;
}
```

### State Machine Handlers

`useUploadStream` maps SSE events from `uploadDocumentsStream()` to `fileStore` state updates:

```mermaid
sequenceDiagram
    participant US as uploadDocumentsStream()
    participant H as useUploadStream handlers
    participant FS as fileStore

    US->>H: onStart(total)
    H->>FS: setUploadSession({ files: all as 'queued', total, done: false })

    loop For each file
        US->>H: onFileStart(index, total, name)
        H->>FS: updateUploadFile(name, f => {...f, stage: 'active'})

        loop For each step
            US->>H: onStepStart(name, step, label)
            H->>FS: updateUploadFile(name, append new UploadStep{state:'active'})
            US->>H: onStepDone(name, step, output)
            H->>FS: updateUploadFile(name, set step.state='done', step.output=output)
        end

        US->>H: onFileDone(name, status, chunks?, reason?, error?)
        H->>FS: updateUploadFile(name, f => {...f, stage, chunks, reason, error})
    end

    US->>H: onSummary(processed, skipped, failed)
    H->>FS: setUploadSession({...session, done: true, processed, skipped, failed})
    Note over H: setUploadProgress('done')
    Note over H: queryClient.invalidateQueries(['documents'])
    Note over H: setTimeout(() => setUploadProgress('idle'), 4000)
```

### Pre-population Pattern

Before any file starts streaming, `onStart` pre-populates `uploadSession.files` with all file names as `stage: "queued"`:

```typescript
const onStart = (total: number) => {
    const files: Record<string, UploadFileState> = {};
    fileList.forEach(f => {
        files[f.name] = { name: f.name, stage: 'queued', steps: [] };
    });
    setUploadSession({ total, processed: 0, skipped: 0, failed: 0, files, done: false });
};
```

This ensures the `UploadProgressPanel` renders all file rows immediately — users see the full queue before any processing starts.

---

## `useDocuments.ts` — Other Hooks

This file also exports several other hooks for document management. These were not changed in this session but are documented here for completeness:

| Hook | TanStack Query type | Purpose |
| :--- | :--- | :--- |
| `useSearchDocuments` | `useQuery` | Wraps `searchDocuments()` API call with caching. |
| `useUploadDocuments` | `useMutation` | Non-streaming upload via `POST /documents/upload`. Still available for non-SSE clients. |
| `useDeleteDocument` | `useMutation` | Deletes a single file; invalidates document cache. |
| `useBulkDeleteDocuments` | `useMutation` | Bulk delete; invalidates document cache. |
| `useBulkTagDocuments` | `useMutation` | Bulk tag merge; invalidates document cache. |

---

## `useTemplates.ts`

Contains a `useTemplates` hook that uses `useQuery` to call `getTemplates()` from the API layer and caches the result. Consumed by `GenerateForm.tsx`.

---

## Related Documentation

- [Frontend Directory Map](./directory_map.md)
- [Stores Deep Dive](./deep_dive_stores.md) — `chatStore` (abortController) and `fileStore` (uploadSession) that these hooks drive
- [Components Deep Dive](./deep_dive_components.md) — `UploadDropzone`/`UploadProgressPanel` and `ChatPage` that use these hooks
- [API Deep Dive](./deep_dive_api.md) — `uploadDocumentsStream()` and `streamQuery()` called by these hooks
- [File Upload Flow](../../use-cases/file_upload_flow.md)
- [Chat Flow](../../use-cases/chat_flow.md)

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
