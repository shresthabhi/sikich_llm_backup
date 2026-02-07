[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
***

# API Logic Diagram: `get_orchestrator`

This flowchart details the logic within the `get_orchestrator` dependency function in `api/dependencies.py`, which implements a thread-safe singleton pattern.

```mermaid
graph TD
    A[Start: get_orchestrator() called] --> B{Is global orchestrator instance None?};
    B -- No --> Z[Return existing instance];

    B -- Yes --> C[Acquire thread lock];
    C --> D{Is global instance still None? (Double-check)};
    D -- No --> E[Release lock];
    E --> Z;

    D -- Yes --> F[from core.orchestrator import ...];
    F --> G[Create new EnhancedAzureRAGOrchestrator() instance];
    G --> H[Assign instance to global variable];
    H --> I[Release lock];
    I --> Z;

    Z[End: Return instance];

    style A fill:#d1ffd6,stroke:#333,stroke-width:2px
    style Z fill:#d1ffd6,stroke:#333,stroke-width:2px
```

### Function Description

The `get_orchestrator` function is a FastAPI dependency that provides a single, shared instance of the `EnhancedAzureRAGOrchestrator` to all API endpoints that need it. It implements a **thread-safe, lazy initialization singleton pattern**.

1.  **Lazy Initialization**: The expensive `EnhancedAzureRAGOrchestrator` object is not created when the application starts. Instead, it is only created the *first time* an API endpoint actually requests it.

2.  **Singleton Pattern**:
    -   A global variable `_orchestrator_instance` holds the instance.
    -   On every call, the function first checks if the instance already exists. If it does, it returns it immediately.
    -   If the instance does not exist, it proceeds to the creation logic.

3.  **Thread Safety**: Because multiple API requests could happen concurrently (in a multi-threaded server environment), there is a race condition where two threads might try to create the orchestrator at the same time. This is prevented using a `threading.Lock` and a **double-checked locking** mechanism:
    -   A thread acquires the lock before attempting to create the instance.
    -   It then *checks again* if the instance is `None`. This is crucial because another thread might have created it in the brief moment before the lock was acquired.
    -   If it's still `None`, the instance is created and assigned.
    -   The lock is released, ensuring only one thread ever performs the creation.

This pattern ensures that the heavyweight orchestrator object is created exactly once, efficiently and safely, and is then reused for all subsequent requests.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
