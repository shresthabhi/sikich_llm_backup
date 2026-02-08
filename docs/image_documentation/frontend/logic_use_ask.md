[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Logic Diagram: `useAsk` Hook

This flowchart details the logic within the `mutationFn` of the `useAsk` hook, found in `frontend/src/hooks/useQuery.ts`. This function orchestrates the entire process of sending a user's question and handling the streaming response.

```mermaid
graph TD
subgraph useAskMutation ["useAsk Mutation"]
    A["Start: mutationFn(question)"] --> B["Get current state from useChatStore <br> (agentMode, messages)"];
    B --> C["Create QueryRequest object <br> (question, chat_history)"];
    C --> D["Call startStreamingMessage() action on store <br> Returns new message ID"];
    D --> E{try...catch block};

    subgraph tryBlock ["try"]
    F["Call api.streamQuery() with: <br> - QueryRequest <br> - agentMode <br> - onToken callback <br> - onSources callback <br> - onError callback"];
    end;

    subgraph catchBlock ["catch"]
    G["Handle full-stream failure"];
    G --> H["Call appendToken() action with error message"];
    end;

    E -- Success --> tryBlock;
    E -- Failure --> catchBlock;

    F -- "token received" --> CB1("onToken callback");
    CB1 --> CB1_A["Call appendToken() action on store"];

    F -- "sources received" --> CB2("onSources callback");
    CB2 --> CB2_A["Call finalizeStream() action on store"];

    F -- "stream error received" --> CB3("onError callback");
    CB3 --> CB3_A["Call appendToken() action with error"];

    CB1_A & CB2_A & CB3_A & H --> Z[End];
end;

style useAskMutation fill:#d1e8ff,stroke:#333;
style tryBlock fill:#e8ffe8,stroke:#333;
style catchBlock fill:#ffe8e8,stroke:#333;
```

### Function Description

The `useAsk` hook returns a `mutation` object from TanStack Query. The core logic resides in its `mutationFn`. This function is not a simple one-line API call; instead, it's an `async` function that manages the entire lifecycle of a streaming query.

1.  **State Gathering**: Before making the API call, it gets the current `agentMode` and the last 10 `messages` from the `useChatStore`. This context is used to build the `QueryRequest` payload.
2.  **Optimistic UI**: It immediately calls the `startStreamingMessage` action on the chat store. This adds an empty assistant message to the UI *before* the response starts, providing an instant "typing..." feel.
3.  **API Call**: It calls the `streamQuery` function from the `api/` layer. This is the key step. Instead of `await`ing a final result, it passes in three callback functions:
    -   `onToken`: This callback will be executed by `streamQuery` every time a new text token arrives from the SSE stream. It calls the `appendToken` action on the chat store to add the new text to the message in the UI.
    -   `onSources`: This callback will be executed once at the end of the stream when the `sources` payload arrives. It calls the `finalizeStream` action to attach the source documents to the message.
    -   `onError`: This callback is executed if the stream itself reports an error, allowing the error to be displayed within the message bubble.
4.  **Error Handling**: The entire `streamQuery` call is wrapped in a `try...catch` block. This handles network-level failures (e.g., the server returning a 500 error), whereas the `onError` callback handles application-level errors reported *within* a successful stream.

This architecture creates a highly responsive and resilient chat interface. It leverages optimistic UI updates, handles real-time data streams, and has multiple layers of error handling.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
