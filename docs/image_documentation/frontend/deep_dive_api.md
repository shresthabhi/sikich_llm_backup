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

The `api` directory serves as the **Data Access Layer** for the frontend application. Its sole purpose is to abstract all HTTP communication with the backend. It provides a clean set of functions, each corresponding to a specific backend endpoint. This centralizes all network request logic, making the application easier to maintain. If the backend API changes, updates only need to be made in this directory, not throughout the component tree or hooks. It acts as a bridge between the frontend's business logic (in hooks) and the external backend service.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`client.ts`** | This file likely contains a generic `apiFetch` function that serves as the foundation for all other API calls. It probably wraps the native `fetch` API to handle setting the base URL, adding default headers (like `Content-Type: application/json`), and performing standardized error handling for non-2xx responses. |
| **`documents.ts`** | This file exports functions for every document-related endpoint. It includes functions like `searchDocuments`, `uploadDocuments`, and `deleteDocument`. Each function uses the generic `apiFetch` from `client.ts` and is strongly typed with the request and response shapes from the `types/` directory. |
| **`query.ts`** | Contains functions for the RAG query endpoints. Crucially, this includes the `streamQuery` function, which contains the complex logic for initiating and consuming a Server-Sent Events (SSE) stream, parsing the data chunks, and calling the appropriate callbacks (`onToken`, `onSources`). |
| **`templates.ts`** | Contains functions for interacting with the document generation template endpoints, such as a function to `listTemplates`. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
