[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Logic Diagram: `useDocuments.ts`

This diagram illustrates the structure of the `useDocuments.ts` hook file. It shows how TanStack Query is used to separate read operations (`useQuery`) from write operations (`useMutation`) and how they interact with the API layer.

```mermaid
graph TD
    subgraph subgraph_0 ["React Components"]
        C(FileTable, UploadDropzone, etc.)
    end;

    subgraph subgraph_1 ["useDocuments.ts"]
        direction TB
        subgraph subgraph_2 ["Read (useQuery)"]
            Q[useSearchDocuments]
        end;
        subgraph subgraph_3 ["Write (useMutation)"]
            M1[useUploadDocuments]
            M2[useDeleteDocument]
            M3[useUpdateTags]
            M4[...]
        end;
    end;
    
    subgraph subgraph_4 ["TanStack Query"]
        direction TB
        Core[QueryClient]
        Inv(invalidateQueries)
    end;

    subgraph subgraph_5 ["api/documents.ts"]
        direction TB
        ApiSearch(searchDocuments)
        ApiUpload(uploadDocuments)
        ApiDelete(deleteDocument)
        ApiUpdate(updateTags)
    end;
    
    C -->|Calls| Q
    C -->|Calls| M1
    C -->|Calls| M2
    C -->|Calls| M3
    
    Q -->|queryFn| ApiSearch
    
    M1 -->|mutationFn| ApiUpload
    M2 -->|mutationFn| ApiDelete
    M3 -->|mutationFn| ApiUpdate
    
    Q -- "Reads from cache" --> Core
    
    M1 -- "onSuccess" --> Inv
    M2 -- "onSuccess" --> Inv
    M3 -- "onSuccess" --> Inv

    Inv -- "Invalidates 'documents' key in" --> Core
    
    style subgraph_0 fill:#d1e8ff,stroke:#333
    style subgraph_1 fill:#d1e8ff,stroke:#333
    style subgraph_5 fill:#d1e8ff,stroke:#333
    style subgraph_4 fill:#f5f5f5,stroke:#555,stroke-dasharray: 5 5

```

### Logic Description

The `useDocuments.ts` file provides a set of custom hooks to manage all interactions with the document resource. It strictly follows the Command Query Responsibility Segregation (CQRS) principle, where read operations (queries) are separated from write operations (mutations).

1.  **Read Operation (`useSearchDocuments`)**:
    -   This hook is built with TanStack Query's `useQuery`.
    -   Its `queryKey` is `['documents', 'search', params]`, which uniquely identifies the query based on its search parameters.
    -   Its `queryFn` is the `searchDocuments` function from the `api/documents.ts` file. TanStack Query calls this function to fetch the data.
    -   It uses `placeholderData: keepPreviousData` to provide a better user experience while new data is loading.
    -   Components use this hook to get the list of documents, along with loading and error states.

2.  **Write Operations (`useUploadDocuments`, `useDeleteDocument`, etc.)**:
    -   Each of these hooks is built with TanStack Query's `useMutation`.
    -   The `mutationFn` for each hook is the corresponding API call from `api/documents.ts` (e.g., `useDeleteDocument` calls `deleteDocument`).
    -   **Crucially**, each mutation includes an `onSuccess` callback.
    -   The `onSuccess` callback calls `queryClient.invalidateQueries({ queryKey: ['documents'] })`. This tells TanStack Query that the data associated with the "documents" key is now stale.
    -   This invalidation automatically triggers a refetch of any active `useSearchDocuments` queries, ensuring the UI updates with the latest data after the mutation is complete (e.g., a deleted document disappears from the table).

This pattern creates a robust and efficient data-fetching and state management system. The components remain simple, and TanStack Query handles all the complex orchestration of caching, background updates, and UI synchronization.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
