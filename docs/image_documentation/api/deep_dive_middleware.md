[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
***

# API Deep Dive: `middleware`

This document provides a detailed breakdown of the `api/middleware` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph api/middleware
        direction LR
        C["cors.py"]
        E["error_handler.py"]
        L["logging.py"]
    end
    style api/middleware fill:#d1ffd6,stroke:#333
```

### Architectural Role

The `middleware` directory contains components that handle **cross-cutting concerns** for the API. In a web framework like FastAPI, middleware is code that processes every request before it hits the specific endpoint logic and every response before it is sent to the client. This architectural pattern is used to implement features that need to be applied globally to all (or most) endpoints, avoiding code duplication in the routers. It allows for a clean separation of business logic (in the routers and services) from application-level concerns like logging, error handling, and security policies.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`cors.py`** | This file configures and adds the **CORS (Cross-Origin Resource Sharing)** middleware. This is a crucial security feature that tells browsers which other domains (e.g., the frontend running on `localhost:5173`) are allowed to make requests to this API. It prevents other websites from making unauthorized requests. |
| **`error_handler.py`** | This file implements a global exception handler. It wraps the entire request-response cycle in a `try...except` block. If any unhandled exception occurs anywhere in the application during a request, this middleware catches it and returns a standardized, user-friendly JSON error response with a `500 Internal Server Error` status code, preventing the server from crashing and leaking stack traces. |
| **`logging.py`** | This file defines middleware for logging incoming HTTP requests. It intercepts every request, logs key information about it (e.g., the method, path, client IP address, and the time taken to process), and then passes it along. This provides a valuable audit trail and is essential for debugging and monitoring API traffic. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
