[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `document_generation`

This document provides a detailed breakdown of the `core/document_generation` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph "core/document_generation"
        direction LR
        TM["template_manager.py"]
        DG["document_generator.py"]
        VC["variable_collector.py"]
    end
    style "core/document_generation" fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `document_generation` directory contains the specialized logic for creating new DOCX files from predefined templates. This feature allows the system to act not just as a repository for existing documents, but also as a factory for new ones, such as Statements of Work (SOWs) or reports. It encapsulates the complexities of file I/O, template parsing (`docxtpl`), and variable substitution, providing a clean interface for the rest of the application (via the `DocumentService`).

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`template_manager.py`** | Responsible for finding, loading, and managing the `.docx` template files from the `templates/` directory. It likely scans the directory, validates templates, and provides a way to retrieve a specific template by its ID. |
| **`document_generator.py`** | This is the core worker of the module. It takes a loaded template, a dictionary of variables (e.g., `{'client_name': 'Acme Corp'}`), and an output format. It uses the `docxtpl` library to substitute the variables into the template and then saves the result as a new DOCX file, which is subsequently uploaded to Azure Blob Storage. |
| **`variable_collector.py`** | This file's role is likely to define the required variables for each template. It may contain logic to inspect a template and determine which variables need to be provided, or it might hold schemas that define the expected input for each `template_id`. This helps in validating API requests for document generation. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
