[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Use Cases Overview](./directory_map.md)
***

# Use Case: Advanced RAG Retrieval Pipeline

This flow details the end-to-end execution of a retrieval request, showing how a user query is transformed through several optimization stages before being returned to the LLM.

## Sequence Diagram

```mermaid
sequenceDiagram
    participant User
    participant QS as Query Service
    participant AR as Advanced Retriever
    participant QR as Query Rewriter
    participant VS as Azure Search (Vector)
    participant RR as Reranker (Cohere/LLM)

    User->>QS: "What was the project budget for Client ABC?"
    QS->>AR: retrieve(query, k=5)
    
    opt Query Rewriting
        AR->>QR: rewrite(query)
        QR-->>AR: ["Client ABC project budget", "Client ABC financial terms SOW"]
    end
    
    loop For each query variant
        AR->>VS: similarity_search(query, k=50, filters)
        VS-->>AR: Returns Top-50 candidate chunks
    end
    
    AR->>AR: Deduplicate chunks by file_hash + content prefix
    
    opt Re-ranking
        AR->>RR: rerank(query, candidates, top_k=5)
        RR-->>AR: Returns Top-5 chunks (scored)
    end
    
    AR-->>QS: List of 5 high-quality Documents
    QS-->>User: Synthesized Answer + Sources
```

## Step Details

### 1. Query Initiation
A query is triggered by the `QueryService` (simple search) or by a `search` tool call within the RAG Agent. The `AdvancedRetriever` is the entry point, initialized with the system's current retrieval configuration.

### 2. Multi-Query Rewriting (Optional)
If enabled, the `QueryRewriter` uses a fast LLM to generate variations of the user's question. This is highly effective for short or ambiguous queries, as it increases the surface area for the search engine to find relevant text.

### 3. Hybrid Search
Each query variation is executed against the Azure AI Search index. The search combines:
- **Vector Search**: Semantic similarity using OpenAI embeddings.
- **Keyword Search**: BM25 keyword matching for exact terms like "ABC" or "Budget".
- **OData Filters**: Hard constraints such as `is_anonymized` or `document_category`.

### 4. Candidate Consolidation
Results from multiple search calls are combined. Chunks are deduplicated to ensure the LLM doesn't receive redundant information, maximizing the value of the context window.

### 5. High-Precision Re-ranking (Optional)
The top candidates (e.g., 50 chunks) are passed to a re-ranker. Unlike the initial vector search which is "fast and broad", the re-ranker is "slow and precise". It evaluates the exact relationship between the *original* query and each *candidate* chunk.

### 6. Final Result Delivery
The final `top_k` documents are returned to the caller. This pipeline ensures that the context provided to the LLM is as relevant, diverse, and high-quality as possible.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Use Cases Overview](./directory_map.md)
