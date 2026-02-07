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
        -RAGAgent _agent
        
        +ask(query) tuple
        +ask_agent(query, history) tuple
        +ask_stream(query) generator
        +ask_agent_stream(query, history) generator
        +get_document_view_url(file_hash, page) str
        #_build_sources(docs) list
    }
    
    class LLMProvider {
        <<Provider>>
        +get_llm(type)
    }

    class RAGAgent {
        <<Agent>>
        +invoke(query, history)
    }

    QueryService --> RAGAgent : Creates & Uses
    QueryService --> LLMProvider : Uses
```

### Class Description

The `QueryService` is the central point for all RAG (Retrieval-Augmented Generation) and search-related operations. It provides methods to answer questions using either a simple retrieval-then-generation pipeline or a more complex agentic workflow.

-   **Dependencies**: It depends on the `vector_store` for finding relevant documents, the `llm_provider` for generating text, and the repositories for fetching metadata to enrich the results (e.g., creating source URLs).

-   **Public Methods**:
    -   `ask()`: Implements the standard RAG pipeline. It performs a similarity search, builds a context, and invokes an LLM to generate an answer based on that context.
    -   `ask_agent()`: Handles more complex queries by invoking the `RAGAgent`. It first ensures the agent is initialized and then passes the query and chat history to the agent's `invoke` method.
    -   `ask_stream()` / `ask_agent_stream()`: Streaming versions of the `ask` methods. They return generators that yield response tokens as they are produced by the LLM, enabling real-time responses in the UI.
    -   `get_document_view_url()`: A utility method that uses the `BlobRepository` to generate a temporary, secure URL (SAS token) to view a specific source document.

-   **Internal Logic**:
    -   `_build_sources()`: A helper method that takes the raw document chunks retrieved from the vector store and formats them into a clean list of source objects, complete with viewable URLs, for the API to return.
    -   **Agent Initialization**: The service lazily initializes the `RAGAgent` the first time `ask_agent` is called.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
