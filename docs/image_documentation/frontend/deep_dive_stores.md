[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Deep Dive: `stores`

This document provides a detailed breakdown of the `frontend/src/stores` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph src/stores
        direction LR
        CS["chatStore.ts"]
        FS["fileStore.ts"]
    end
    style src/stores fill:#d1e8ff,stroke:#333
```

### Architectural Role

The `stores` directory is the home of the application's **global client-side state**, managed by the Zustand library. While TanStack Query manages *server* state (data fetched from the backend), Zustand manages state that is purely ephemeral and lives only in the browser, but needs to be accessible by multiple, distant components without prop drilling. This provides a lightweight, scalable solution for managing shared UI state across page transitions and component trees.

---

## `chatStore.ts`

This Zustand store holds all state related to the current chat session.

### State Interface

```typescript
interface ChatState {
    messages: Message[];
    isLoading: boolean;
    agentMode: boolean;
    abortController: AbortController | null;  // NEW — per-request abort handle

    // Message actions
    addUserMessage(content: string): void;
    addAssistantMessage(content: string, sources: Source[]): void;
    appendToken(token: string): void;
    finalizeStream(sources: Source[]): void;
    clearMessages(): void;           // Calls abortStream() before clearing

    // Stream abort actions (NEW)
    setAbortController(ctrl: AbortController | null): void;
    abortStream(): void;             // Calls .abort() on stored controller, then nulls it
}
```

### `abortController` / `abortStream` — Stream Cancellation (NEW)

These additions enable the "New Chat" button and Escape key to immediately cancel an in-flight SSE stream:

- `abortController: AbortController | null`: Holds the active `AbortController` for the current stream request. `null` when no stream is active.
- `setAbortController(ctrl)`: Called by `useAsk` at the start of each mutation to register the controller, and in `onSettled` to clear it after the stream finishes.
- `abortStream()`: Calls `.abort()` on the stored controller (no-op if `null`), then sets it to `null`. Safe to call at any time — calling it when idle is a no-op.
- `clearMessages()`: Updated to call `get().abortStream()` before wiping the messages array. This ensures "New Chat" always cancels the in-flight fetch before clearing the UI.

**Store signature change**: `create<ChatState>((set, _get)` was changed to `(set, get)` to allow `clearMessages` to access other actions via `get()`.

### State Machine for Streaming

```mermaid
stateDiagram-v2
    [*] --> Idle: Initial state
    Idle --> Streaming: useAsk.mutationFn() \n sets abortController, isLoading=true
    Streaming --> Idle: onSettled() \n nulls abortController, isLoading=false
    Streaming --> Aborted: clearMessages() or abortStream() \n .abort() called on controller
    Aborted --> Idle: AbortError silently swallowed \n isLoading=false via onSettled
```

---

## `fileStore.ts`

This Zustand store holds global state related to the file management UI.

### State Interface (additions in 2026-02-18 session)

```typescript
interface FileStore {
    // Pre-existing state
    uploadProgress: 'idle' | 'uploading' | 'done' | 'error';
    setUploadProgress(status: ...): void;
    // ... search filters, pagination, etc.

    // NEW — SSE upload session state
    uploadSession: UploadSessionState | null;
    setUploadSession(s: UploadSessionState | null): void;
    updateUploadFile(name: string, updater: (f: UploadFileState) => UploadFileState): void;
}
```

### `uploadSession` — Per-File SSE Progress State (NEW)

`uploadSession` holds the complete state of an active streaming upload, consumed by `UploadProgressPanel` in `UploadDropzone.tsx`.

```typescript
interface UploadSessionState {
    total: number;
    processed: number;
    skipped: number;
    failed: number;
    files: Record<string, UploadFileState>;  // keyed by filename
    done: boolean;
}

interface UploadFileState {
    name: string;
    stage: 'queued' | 'active' | 'done' | 'skipped' | 'failed';
    steps: UploadStep[];
    chunks?: number;
    error?: string;
    reason?: string;
}

interface UploadStep {
    id: UploadStepId;   // "hash" | "extract" | "upload" | "chunk" | "summary" | "entities" | "graph"
    label: string;
    state: 'pending' | 'active' | 'done';
    output?: string;
}
```

### `uploadSession` State Machine

```mermaid
stateDiagram-v2
    [*] --> null: Initial / after close
    null --> SessionActive: useUploadStream.start() fires onStart\n setUploadSession({files: all as 'queued', done: false})
    SessionActive --> SessionActive: onFileStart → file stage='active'\n onStepStart → new step with state='active'\n onStepDone → step.state='done', output set\n onFileDone → file stage='done'/'skipped'/'failed'
    SessionActive --> SessionDone: onSummary → session.done=true
    SessionDone --> null: User clicks "Close" button\n setUploadSession(null)
```

### Key Behaviours

- **Pre-population**: `useUploadStream`'s `onStart` handler pre-populates `uploadSession.files` with ALL file names as `stage: "queued"` before the first file starts processing. This makes the UI show all rows immediately.
- **Immutable updates**: `updateUploadFile(name, updater)` uses the `updater` function pattern for immutable state updates. It is a no-op if `uploadSession` is `null`.
- **Cache invalidation**: After `onSummary` fires, `useUploadStream` calls `queryClient.invalidateQueries(["documents"])` to refresh the file list, then resets `uploadProgress` to `"idle"` after 4 seconds.

---

## Related Documentation

- [Frontend Directory Map](./directory_map.md)
- [Hooks Deep Dive](./deep_dive_hooks.md) — `useAsk` and `useUploadStream` that drive these stores
- [Components Deep Dive](./deep_dive_components.md) — `UploadProgressPanel`, `ChatPage` that consume these stores
- [File Upload Flow](../../use-cases/file_upload_flow.md) — end-to-end SSE upload flow
- [Chat Flow](../../use-cases/chat_flow.md) — end-to-end chat flow including abort

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
