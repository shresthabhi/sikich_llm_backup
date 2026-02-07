[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Layer: Directory Map

This document provides a visual map and functional description of the `frontend` directory, which contains the React-based single-page application.

```mermaid
graph TD
    subgraph frontend
        direction TB
        
        %% Top-level files
        F1("index.html")
        F2("package.json")
        F3("vite.config.ts")
        
        %% Source Directory
        SRC("src/")
        
        %% Connections from frontend
        frontend --> F1 & F2 & F3
        frontend --> SRC

        subgraph src
            direction TB
            SF1("main.tsx")
            SF2("App.tsx")
            
            D1("api/")
            D2("components/")
            D3("hooks/")
            D4("stores/")
            D5("types/")
        end
        
        SRC --> SF1 & SF2
        SRC --> D1 & D2 & D3 & D4 & D5
        
        subgraph api
            D1 --> D1F1("client.ts")
            D1 --> D1F2("documents.ts")
            D1 --> D1F3("query.ts")
            D1 --> D1F4("templates.ts")
        end
        
        subgraph components
            D2 --> D2D1("chat/")
            D2 --> D2D2("documents/")
            D2 --> D2D3("files/")
            D2 --> D2D4("layout/")
            D2 --> D2D5("ui/")
        end
        
        subgraph hooks
            D3 --> D3F1("useDocuments.ts")
            D3 --> D3F2("useQuery.ts")
            D3 --> D3F3("useTemplates.ts")
        end

        subgraph stores
            D4 --> D4F1("chatStore.ts")
            D4 --> D4F2("fileStore.ts")
        end
        
        subgraph types
            D5 --> D5F1("api.ts")
        end
    end

    style frontend fill:#d1e8ff,stroke:#333,stroke-width:2px
```

### Functional Descriptions

| Path | Item | Description |
| :--- | :--- | :--- |
| `frontend/` | **index.html** | The main HTML entry point of the application, where the React app is mounted. |
| `frontend/` | **package.json** | Defines project metadata, dependencies (React, Zustand, etc.), and scripts (`dev`, `build`, `lint`). |
| `frontend/` | **vite.config.ts**| Configuration file for the Vite build tool, defining plugins and server options. |
| `frontend/` | **src/** | The main source code directory for the entire React application. |
| `frontend/src/` | main.tsx | The root of the React application; it renders the `App` component into the DOM. |
| `frontend/src/` | App.tsx | The top-level component that sets up routing and the main application layout. |
| `frontend/src/` | **api/** | Contains functions responsible for making HTTP requests to the backend API. |
| `frontend/src/api/` | client.ts | A generic API client (likely using `fetch` or `axios`) that handles base URLs, headers, and error handling. |
| `frontend/src/api/`| documents.ts | API calls related to document management (uploading, listing, deleting). |
| `frontend/src/api/`| query.ts | API calls for the RAG endpoints, including the logic for handling streaming responses (SSE). |
| `frontend/src/api/`| templates.ts | API calls for fetching document generation templates. |
| `frontend/src/` | **components/** | The UI of the application, broken down into reusable React components. |
| `frontend/src/components/` | chat/ | Components that make up the chat interface (`ChatPage`, `MessageBubble`, etc.). |
| `frontend/src/components/` | documents/ | Components related to listing and generating documents (`DocumentsPage`, `GenerateForm`). |
| `frontend/src/components/` | files/ | Components for file management (`FilesPage`, `FileTable`, `UploadDropzone`). |
| `frontend/src/components/` | layout/ | High-level layout components, such as the main header or navigation. |
| `frontend/src/components/` | ui/ | Generic, reusable UI building blocks like `Button`, `Modal`, and `Input`. |
| `frontend/src/` | **hooks/** | Custom React hooks that encapsulate business logic and state management. |
| `frontend/src/hooks/` | useDocuments.ts | Hook for managing document state, including fetching, uploading, and deleting documents (uses TanStack Query). |
| `frontend/src/hooks/` | useQuery.ts | Hook for handling the chat functionality, including sending questions and managing streaming responses. |
| `frontend/src/hooks/` | useTemplates.ts | Hook for fetching and managing the list of available document templates. |
| `frontend/src/` | **stores/** | Global state management using Zustand. |
| `frontend/src/stores/` | chatStore.ts | Zustand store for managing the state of the chat interface (messages, loading status, agent mode). |
| `frontend/src/stores/` | fileStore.ts | Zustand store for managing global file-related state (e.g., upload progress, filters). |
| `frontend/src/` | **types/** | Contains TypeScript type definitions. |
| `frontend/src/types/` | api.ts | TypeScript interfaces that define the shape of the data exchanged with the backend API (matches the API schemas). |

---

### Deep Dive & Logic Flows

- **[Internal Dependency Graph](./internal_dependencies.md)**: See the data flow between components, hooks, and stores.
- **Sub-folder Analysis**:
    - [API](./deep_dive_api.md)
    - [Components](./deep_dive_components.md)
    - [Hooks](./deep_dive_hooks.md)
    - [Stores](./deep_dive_stores.md)
    - [Types](./deep_dive_types.md)
- **Key Hook Logic Diagrams**:
    - [useAsk Hook](./logic_use_ask.md)
    - [useDocuments Hook](./logic_use_documents.md)

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)

