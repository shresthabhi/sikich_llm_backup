[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Deep Dive: `types`

This document provides a detailed breakdown of the `frontend/src/types` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph src/types
        direction LR
        A["api.ts"]
    end
    style src/types fill:#d1e8ff,stroke:#333
```

### Architectural Role

The `types` directory serves as the single source of truth for **data shapes** within the frontend application. By using TypeScript `interface` or `type` definitions, it provides a "data contract" that is used by all other layers of the frontend: the API layer, the hooks, the stores, and the components. This ensures type safety and consistency across the application, preventing a wide class of bugs related to data structure mismatches. It also vastly improves developer experience by providing autocompletion and static analysis.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`api.ts`** | This is the most critical file in the directory. It contains TypeScript definitions for all the data structures that are exchanged with the backend API. The types defined here (e.g., `ChatMessage`, `DocumentMeta`, `UploadResult`) should directly mirror the Pydantic models defined in the backend's `api/schemas/` directory. This alignment is key to ensuring seamless and type-safe communication between the frontend and backend. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
