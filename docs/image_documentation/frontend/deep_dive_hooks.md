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

The `hooks` directory is the **Logic Layer** or "Controller" layer of the frontend application. It contains custom React hooks that encapsulate all the business logic, state management, and data-fetching logic for a given feature. This is a powerful pattern that separates the "how" from the "what." The components (the "what") know what they need to display, and they call hooks to get that data, without needing to know *how* it's fetched, cached, or updated. This makes the components cleaner and the business logic reusable and testable in isolation.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`useDocuments.ts`** | This hook centralizes all logic for document management. It exports multiple hooks, each built with TanStack Query's `useQuery` or `useMutation`. For example, `useSearchDocuments` wraps the `searchDocuments` API call in a `useQuery` to handle fetching and caching, while `useUploadDocuments` wraps the `uploadDocuments` API call in a `useMutation` to handle the upload process. It also manages invalidating the document cache after mutations to ensure the UI stays up-to-date. |
| **`useQuery.ts`** | This hook, specifically the `useAsk` function within it, is dedicated to the chat functionality. It uses `useMutation` from TanStack Query to handle sending a new question. Crucially, its `mutationFn` calls the `streamQuery` API function and interacts with the `useChatStore` to progressively build the assistant's response in the UI as tokens arrive. |
| **`useTemplates.ts`** | This hook is responsible for fetching the list of available document generation templates. It likely contains a `useTemplates` hook that uses `useQuery` to call the `getTemplates` function from the API layer and caches the result. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
