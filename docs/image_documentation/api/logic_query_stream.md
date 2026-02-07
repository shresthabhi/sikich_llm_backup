[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
***

# API Logic Diagram: `query_stream`

This flowchart details the logic within the `query_stream` endpoint in `api/routers/query.py`, which handles streaming chat responses.

```mermaid
graph TD
    A[Start: POST /query/stream] --> B{Receive QueryRequest body};
    B --> C[Get Core Orchestrator];
    C --> D["Define event_generator() function"];
    D --> E[Return StreamingResponse(event_generator())];
    E --> Z[End: Response stream begins];

    subgraph "event_generator() Logic"
        direction TB
        G[Call orchestrator.query_service.ask_stream(question)];
        G --> H{Loop through (token, sources) tuples from service};
        H -- "token is not None" --> I[yield 'data: {"token": ...}' event];
        I --> H;
        H -- "sources is not None" --> J[yield 'data: {"sources": ...}' event];
        J --> H;
        H -- "Loop finished" --> K[yield 'data: [DONE]' event];
    end

    subgraph "Error Handling"
        T["try...except Exception"]
        T -- on exception --> U[yield 'data: {"error": ...}' event];
    end

    D -.-> T;
    T -.-> G;
    
```

### Function Description

The `query_stream` function provides a real-time, streaming response to a user's query using the **Server-Sent Events (SSE)** protocol. This is essential for a responsive chat UI.

1.  **Receive Request**: The endpoint accepts a `QueryRequest` in its JSON body.
2.  **Get Orchestrator**: It retrieves the singleton instance of the `core` orchestrator.
3.  **Define Generator**: The core of its logic is a nested function, `event_generator()`. This function is a Python [generator](https://wiki.python.org/moin/Generators) that will produce the data for the stream.
4.  **Return StreamingResponse**: The endpoint immediately returns a `StreamingResponse` object, passing the `event_generator` to it. FastAPI handles invoking the generator and streaming its yielded values to the client. This is non-blocking; the HTTP connection is held open while the generator runs.
5.  **Generator Execution**:
    -   It calls the `ask_stream` method on the `core` layer's `QueryService`. This method is also a generator.
    -   It loops through the results yielded by `ask_stream`. Each result is a tuple containing either a text `token` or a list of `sources`.
    -   For each item, it formats it as a `data: {...}` string according to the SSE protocol and `yield`s it. This sends one event chunk to the client.
    -   A `try...except` block wraps the logic to catch any errors during the stream and yield a specific error event.
    -   Finally, it yields a `[DONE]` message to signal the end of the stream to the client.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
