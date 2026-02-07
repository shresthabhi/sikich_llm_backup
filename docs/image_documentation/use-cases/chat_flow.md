[< Back to Documentation Hub](../../documentation_guide.md)
***

# Sequence Diagram: Chatting/Messaging Flow

This diagram illustrates the sequence of events that occur when a user sends a message in the chat interface, focusing on the streaming response mechanism.

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend (React SPA)
    participant API as API Layer (FastAPI)
    participant Core as Core Logic (QueryService)
    participant LLM as Azure OpenAI
    participant VS as Azure AI Search (Vector Store)

    style FE fill:#d1e8ff,stroke:#333
    style API fill:#d1ffd6,stroke:#333
    style Core fill:#ffe8d1,stroke:#333

    User->>+FE: Enters a question and sends
    FE->>FE: Adds user message to chat history
    FE->>+API: POST /api/query/{agent}/stream (SSE Request)
    
    API->>+Core: ask_stream(question, history)
    
    Core->>VS: 1. Similarity search for relevant documents
    VS-->>Core: Returns relevant document chunks
    
    Core->>+LLM: 2. Ask question with context from documents
    
    LLM-->>-Core: 3. Streams back response (tokens)
    
    loop For each token
        Core-->>-API: yield token
        API-->>-FE: data: {"token": "..."}
        FE->>FE: Appends token to current message
    end

    Core->>Core: 4. Gathers source document metadata
    Core-->>API: yield sources
    API-->>FE: data: {"sources": [...]}
    FE->>FE: Finalizes message and displays sources
    
    API-->>FE: data: [DONE]
    FE-->>-User: Displays complete answer with sources

```

### Workflow Description

1.  **User Input**: The user types a message in the React frontend and submits it.
2.  **Frontend Action**: The frontend adds the user's message to the local chat state and sends a `POST` request to the backend. The endpoint (`/api/query/stream` or `/api/query/agent/stream`) is chosen based on whether "Agent Mode" is active. The request is a Server-Sent Events (SSE) connection to handle streaming.
3.  **API Handling**: The FastAPI backend receives the request and delegates it to the `QueryService` within the `Core` layer.
4.  **Core RAG Process**:
    1.  **Search**: The `QueryService` queries the `Azure AI Search` vector store to retrieve document chunks relevant to the user's question.
    2.  **Augment & Ask**: It constructs a prompt containing the user's question and the retrieved context and sends it to the `Azure OpenAI` chat model, requesting a streaming response.
    3.  **Stream Tokens**: As the LLM generates the response, the `QueryService` receives tokens one by one. Each token is immediately yielded back through the API layer to the frontend.
    4.  **Finalize Sources**: After the token stream is complete, the `QueryService` gathers the metadata for the source documents and yields a final payload containing this information.
5.  **Frontend Rendering**: The frontend listens for events from the SSE stream. It appends each `token` to the message bubble in real-time. When it receives the `sources` payload, it finalizes the message and attaches the source information.
6.  **Completion**: The stream is closed, and the user sees the complete, generated answer with verifiable sources.

---

### Relevant Code Files

- **Frontend Logic**: [frontend/src/hooks/useQuery.ts](../../frontend/logic_use_ask.md)
- **API Endpoint**: [api/routers/query.py](../../api/logic_query_stream.md)
- **Core Service**: [core/services/query_service.py](../../core/logic_query_service.md)

***
[< Back to Documentation Hub](../documentation_guide.md)

