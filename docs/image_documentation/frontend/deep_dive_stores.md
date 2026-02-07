[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Deep Dive: `stores`

This document provides a detailed breakdown of the `frontend/src/stores` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph src/stores
        direction LR
        CS["chatStore.ts"]
        FS["fileStore.ts"]
    end
    style src/stores fill:#d1e8ff,stroke:#333
```

### Architectural Role

The `stores` directory is the home of the application's **global client-side state**, managed by the Zustand library. While TanStack Query is used for managing *server* state (data that lives on the backend), Zustand is used for state that is purely ephemeral and lives only in the browser, but needs to be accessed by multiple, distant components without passing props down through many layers ("prop drilling"). This provides a lightweight, scalable solution for managing shared UI state.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`chatStore.ts`** | This Zustand store holds all the state related to the current chat session. This includes the array of `messages`, the `isLoading` flag for showing typing indicators, and the current `agentMode`. It also defines the "actions" that can modify this state, such as `addUserMessage`, `appendToken`, and `finalizeStream`. The `useAsk` hook calls these actions to update the UI in real-time. |
| **`fileStore.ts`** | This store holds global state related to the file management UI. This could include things like the current search filters, the selected files for a bulk action, or the global `uploadProgress` status (`idle`, `uploading`, `done`, `error`) that multiple components might need to react to. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
