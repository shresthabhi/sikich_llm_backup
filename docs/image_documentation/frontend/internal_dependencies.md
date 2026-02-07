[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Layer: Internal Dependency Graph

This diagram illustrates the data and dependency flow within the `frontend/src` directory, showcasing a modern React architecture using hooks for logic and state management.

```mermaid
graph TD
    subgraph subgraph_0 ["User Interface"]
        direction LR
        C(Components)
    end;

    subgraph subgraph_1 ["Logic & State"]
        direction LR
        H(Hooks)
        S(Stores)
    end;
    
    subgraph subgraph_2 ["Data"]
        direction LR
        A(API Functions)
        T(Types)
    end;

    subgraph subgraph_3 ["External Libraries"]
        TQ(TanStack Query)
        Z(Zustand)
    end;

    %% Connections
    C -->|Calls functions from| H
    
    H -->|Calls action on| TQ
    H -->|Gets/sets state with| S

    TQ -- "Manages server state" --> TQ
    TQ -- "Calls" --> A
    
    S -- "Built with" --> Z
    
    A -->|Uses for data shapes| T
    H -->|Uses for data shapes| T
    C -->|Uses for data shapes| T

    %% Style definitions
    style subgraph_0 fill:#d1e8ff,stroke:#333,stroke-width:2px
    style subgraph_1 fill:#d1e8ff,stroke:#333,stroke-width:2px
    style Data fill:#d1e8ff,stroke:#333,stroke-width:2px
    
    classDef lib fill:#f5f5f5,stroke:#555,stroke-width:1px,stroke-dasharray: 5 5
    class TQ,Z lib
```

### Dependency Flow Description

The frontend architecture follows a clear, unidirectional data flow pattern, separating UI, logic, and data fetching concerns.

1.  **Components (`components/`) - The View Layer**:
    -   These are the React components that the user sees and interacts with.
    -   They are designed to be as "dumb" as possible, meaning they contain minimal logic.
    -   When a user action occurs (e.g., a button click), the component calls a corresponding function from a custom hook. For example, `ChatInput` calls the `mutate` function returned by the `useAsk` hook.

2.  **Hooks (`hooks/`) - The Logic/Controller Layer**:
    -   This is the heart of the frontend's business logic. Each hook encapsulates the logic for a specific feature (e.g., `useDocuments` for all document-related actions).
    -   **Server State**: For interacting with the backend, hooks use the **`TanStack Query`** library (`useQuery` for fetching data, `useMutation` for creating/updating/deleting data). They pass functions from the `api/` directory to TanStack Query, which handles the complexities of network requests, caching, loading states, and error handling.
    -   **Client State**: For purely client-side state that needs to be shared globally (e.g., the list of messages in the chat window), hooks interact directly with **Zustand stores** from the `stores/` directory.

3.  **Stores (`stores/`) - The Global State Layer**:
    -   These files define global state stores using **Zustand**. A store holds a piece of state and the functions (actions) that can modify it.
    -   This is used for state that is shared across many components but does not persist on the server, such as the `agentMode` toggle or the contents of the current chat session.

4.  **API Functions (`api/`) - The Data Access Layer**:
    -   This layer is responsible for the actual communication with the backend REST API.
    -   It contains strongly-typed functions (e.g., `searchDocuments`, `streamQuery`) that correspond to individual backend endpoints.
    -   These functions handle the details of `fetch`, setting headers, and serializing request bodies. They are consumed by the hooks via TanStack Query.

5.  **Types (`types/`)**:
    -   Contains TypeScript definitions for the data structures used throughout the app, especially the request and response payloads for the API. This ensures type safety and consistency from the data layer all the way to the view layer.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
