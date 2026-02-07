[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `models`

This document provides a detailed breakdown of the `core/models` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph subgraph_0 ["core/models"]
        direction LR
        M["metadata.py"]
    end;
    style subgraph_0 fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `models` directory is responsible for defining the core data structures of the application. Its architectural role is to create a single source of truth for the shape of the data that the application works with. By using Pydantic models, it ensures that data is validated, typed, and consistent as it moves between different layers of the application, from the database to the API. This prevents data-related errors and makes the application more robust and maintainable. It serves as a contract for what constitutes a valid `FileMetadata` object.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`metadata.py`** | This file contains the `FileMetadata` Pydantic model. This class defines all the fields associated with a document stored in the system, such as `file_hash`, `original_filename`, `file_size`, `tags`, `status`, `blob_name`, `chunk_ids`, and enriched data like `short_summary` and `extracted_entities`. It includes type annotations, default values, and validation rules, ensuring data integrity whenever a metadata object is created or modified. This model is used by the repositories when saving to/reading from Azure Table Storage and by services when passing metadata information. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
