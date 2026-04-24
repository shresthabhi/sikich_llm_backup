[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Layer: Stream Interruption (AbortController)

This document details the usage of the standard `AbortController` API to gracefully cancel long-running server-sent streams (both for RAG queries and document uploads).

## Sequence Diagram: Query Abort

When a user clicks "Stop" during a RAG query generation, the frontend immediately terminates the HTTP connection.

```mermaid
sequenceDiagram
    participant User
    participant ChatStore
    participant useAsk
    participant streamQuery
    participant API as FastAPI Backend

    User->>useAsk: Submits question
    useAsk->>ChatStore: setAbortController(new AbortController())
    useAsk->>streamQuery: calls with signal
    streamQuery->>API: POST /query/stream
    API-->>streamQuery: SSE Stream (tokens...)
    
    User->>ChatStore: Clicks "Stop"
    ChatStore->>ChatStore: abortController.abort()
    useAsk->>useAsk: Catches AbortError (silent)
    streamQuery->>streamQuery: Promise rejects with AbortError
    streamQuery--xAPI: Connection closed
    ChatStore->>ChatStore: setAbortController(null)
```

## Key Components

### useAsk Hook

Located in `frontend/src/hooks/useAsk.ts`. It wraps the `streamQuery` call and manages the `AbortController` lifecycle.

1.  **Creation**: On mutation start, it creates a `new AbortController()` and stores it in the `chatStore`.
2.  **Termination**: It passes `ctrl.signal` into the `streamQuery` API function.
3.  **Handling**: It includes a specialized `try...catch` block that specifically looks for `AbortError`. If caught, it simply returns silently without showing an error message to the user.
4.  **Cleanup**: In the `onSettled` block (success or error), it resets the controller in the store to `null`.

### apiFetch / streamQuery

The lower-level API calls in `frontend/src/api/client.ts` and `frontend/src/api/query.ts` pass the provided `signal` directly into the native `fetch()` call.

```typescript
// Inside streamQuery()
const res = await fetch("/api/query/stream", {
  method: "POST",
  body: JSON.stringify(req),
  signal: signal, // <--- This enables cancellation
});
```

## Implementation Notes

- **Network Termination**: Aborting the controller immediately closes the TCP connection. The browser sends a `TCP FIN` or `RST` to the server.
- **Backend Responsibility**: The FastAPI backend must be configured to handle client disconnects. If the backend is using a `StreamingResponse` with an async generator, the generator will raise an `anyio.BrokenResourceError` or `asyncio.CancelledError` when the client disconnects, allowing the backend to stop the LLM call and free up resources.
- **Zustand Store**: By storing the `AbortController` in the `chatStore`, the UI can render a "Stop" button that is visible only when a stream is active.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
