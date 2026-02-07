[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
***

# API Deep Dive: `schemas`

This document provides a detailed breakdown of the `api/schemas` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph api/schemas
        direction LR
        D["documents.py"]
        Q["query.py"]
        R["responses.py"]
    end
    style api/schemas fill:#d1ffd6,stroke:#333
```

### Architectural Role

The `schemas` directory is responsible for defining the **Data Transfer Objects (DTOs)**, or the "data contracts," for the API layer. Using Pydantic models, it specifies the exact shape, types, and validation rules for all incoming request bodies and outgoing response payloads. This serves several critical architectural purposes:
1.  **Validation**: FastAPI automatically uses these models to validate incoming JSON, immediately rejecting malformed requests with a clear error.
2.  **Serialization**: FastAPI uses the models to serialize outgoing data, ensuring a consistent and predictable JSON structure.
3.  **Documentation**: These models are the source of truth for the automatically generated OpenAPI (Swagger) documentation, making the API self-documenting.
4.  **Decoupling**: It decouples the API's public-facing data structures from the internal data models used in the `core` layer, allowing them to evolve independently.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`documents.py`** | Contains all Pydantic models related to the document management endpoints. This includes models for request bodies like `TagsUpdate` and `GenerateDocumentRequest`, as well as response models like `UploadResult`. |
| **`query.py`** | Defines the Pydantic models for the query endpoints. This includes the `QueryRequest` model, which defines the structure for asking a question (including the question text and optional chat history), and the `QueryResult` model for the response. |
| **`responses.py`** | Defines the standard response envelope used by the entire API. The `APIResponse` model likely has fields for `success` (boolean), `data` (the actual payload), and `error` (a message if something went wrong). All API responses are wrapped in this structure for consistency. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
