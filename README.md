# Sikich Assistant - Enterprise RAG System

This repository contains the source code for the Sikich Assistant, an enterprise-grade Retrieval-Augmented Generation (RAG) system built on Microsoft Azure.

## Project Vision

The goal of this project is to provide a robust and scalable platform for document-based question answering. The system allows users to upload documents in various formats, which are then processed, indexed, and made available for querying via a conversational chat interface. It leverages a modern, decoupled architecture with a React frontend, a FastAPI backend, and a suite of Azure services for persistence and AI capabilities.

---

## Visual Documentation Hub

This project includes a comprehensive suite of visual documentation to aid in understanding the architecture and workflows. The diagrams are generated using Mermaid.js and provide a multi-layered view of the system.

**Start your exploration at the main guide:**

-   **[<img src="https://raw.githubusercontent.com/mermaid-js/mermaid/develop/docs/img/mermaid-icon-only.svg" width="20" height="20"> Main Documentation Hub](./docs/documentation_guide.md)**

### Quick Access

| Diagram | Description | Link |
| :--- | :--- | :--- |
| 🏛️ **System Architecture** | A high-level C4-style view of the entire system. | **[View Diagram](./docs/image_documentation/architecture/system_architecture.md)** |
| 💬 **Chat Flow** | Sequence diagram for the primary user query workflow. | **[View Diagram](./docs/image_documentation/use-cases/chat_flow.md)** |
| 📤 **File Upload Flow** | Sequence diagram for the document ingestion process. | **[View Diagram](./docs/image_documentation/use-cases/file_upload_flow.md)** |
| 核心 **Core Layer** | Business logic, services, and repositories. | **[View Module](./docs/image_documentation/core/directory_map.md)** |
| 🔌 **API Layer** | FastAPI routers, schemas, and dependencies. | **[View Module](./docs/image_documentation/api/directory_map.md)** |
| 🖥️ **Frontend Layer** | React components, hooks, and stores. | **[View Module](./docs/image_documentation/frontend/directory_map.md)** |
| 🚀 **Deployment Layer** | Docker and Azure deployment assets. | **[View Module](./docs/image_documentation/deployment/directory_map.md)** |

---

### Documentation Index

```
docs/image_documentation/
├── architecture/
│   └── [system_architecture.md](./docs/image_documentation/architecture/system_architecture.md)
├── use-cases/
│   ├── [chat_flow.md](./docs/image_documentation/use-cases/chat_flow.md)
│   ├── [document_triggers_analysis.md](./docs/image_documentation/use-cases/document_triggers_analysis.md)
│   ├── [file_upload_flow.md](./docs/image_documentation/use-cases/file_upload_flow.md)
│   └── [reprocessing_flow.md](./docs/image_documentation/use-cases/reprocessing_flow.md)
├── core/
│   ├── [directory_map.md](./docs/image_documentation/core/directory_map.md)
│   ├── [internal_dependencies.md](./docs/image_documentation/core/internal_dependencies.md)
│   ├── ... (Deep Dives & Logic Diagrams)
├── api/
│   ├── [directory_map.md](./docs/image_documentation/api/directory_map.md)
│   ├── [internal_dependencies.md](./docs/image_documentation/api/internal_dependencies.md)
│   ├── ... (Deep Dives & Logic Diagrams)
├── frontend/
│   ├── [directory_map.md](./docs/image_documentation/frontend/directory_map.md)
│   ├── [internal_dependencies.md](./docs/image_documentation/frontend/internal_dependencies.md)
│   ├── ... (Deep Dives & Logic Diagrams)
└── deployment/
    ├── [directory_map.md](./docs/image_documentation/deployment/directory_map.md)
    ├── [internal_dependencies.md](./docs/image_documentation/deployment/internal_dependencies.md)
    └── ... (Deep Dives & Logic Diagrams)
```

---

### How to Use This Documentation

-   **Mermaid Diagrams**: Most of the diagrams are rendered using Mermaid.js. GitHub natively supports rendering these diagrams.
-   **High-Density Diagrams**: Some diagrams are dense. For better viewing, you can zoom in. Most modern browsers support zooming in on images or parts of a page.
-   **Navigation**: All documents contain navigation links at the top and bottom to easily move between the high-level overviews and the detailed diagrams.
