[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Deep Dive: `components`

This document provides a detailed breakdown of the `frontend/src/components` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph src/components
        direction TB
        Chat["chat/"]
        Docs["documents/"]
        Files["files/"]
        Layout["layout/"]
        UI["ui/"]
    end
    
    subgraph "chat/"
        direction LR
        CP["ChatPage.tsx"]
        CI["ChatInput.tsx"]
        ML["MessageList.tsx"]
    end
    
    subgraph "files/"
        direction LR
        FP["FilesPage.tsx"]
        FT["FileTable.tsx"]
        UD["UploadDropzone.tsx"]
    end
    
    subgraph "ui/"
        direction LR
        B["Button.tsx"]
        M["Modal.tsx"]
        I["Input.tsx"]
    end
    
    style src/components fill:#d1e8ff,stroke:#333
```

### Architectural Role

The `components` directory is the **View Layer** of the application. It contains all the reusable React components that make up the user interface. The directory is structured by feature or domain, which is a common and effective pattern for organizing a component-based application. This structure makes it easy to find and manage the UI code related to a specific part of the application. The goal of this layer is to be primarily presentational; components receive data and functions as props (usually from hooks) and are responsible for rendering the UI and attaching event handlers.

---

### Technical Breakdown

| Subfolder | Role |
| :--- | :--- |
| **`chat/`** | Contains all components related to the core chat experience. `ChatPage.tsx` likely assembles the different parts, `ChatInput.tsx` provides the text input and send button, and `MessageList.tsx` is responsible for rendering the list of `MessageBubble.tsx` components. |
| **`documents/`** | Components for the document generation feature. `DocumentsPage.tsx` is the main view, and `GenerateForm.tsx` is the form for selecting a template and entering variables. |
| **`files/`** | Contains components for the file management section of the application. `FilesPage.tsx` is the top-level component, which likely includes the `FileTable.tsx` for displaying documents and the `UploadDropzone.tsx` for adding new ones. It also includes components for filtering and bulk actions. |
| **`layout/`** | Holds high-level, structural components that are used across multiple pages. This typically includes components like `Header.tsx`, `Sidebar.tsx`, or a main `PageLayout.tsx` that wraps the content of every page. |
| **`ui/`** | This is a library of generic, "dumb" UI primitives. These are the fundamental building blocks of the design system, such as `Button.tsx`, `Modal.tsx`, `Input.tsx`, and `Badge.tsx`. These components have no business logic and are highly reusable throughout the entire application. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
