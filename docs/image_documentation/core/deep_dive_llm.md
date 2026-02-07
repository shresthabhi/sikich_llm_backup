[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `llm`

This document provides a detailed breakdown of the `core/llm` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph subgraph_0 ["core/llm"]
        direction LR
        P["provider.py"]
    end;
    style subgraph_0 fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `llm` directory acts as a centralized access point for all Large Language Model interactions. Its primary purpose is to abstract away the specifics of the LLM provider (in this case, Azure OpenAI) and provide a consistent, simplified interface for the rest of the application. It implements the Factory or Provider pattern, allowing different parts of the system to request a model with specific capabilities (e.g., "fast" for summarization, "smart" for agentic reasoning, "embedding" for vectorization) without needing to know the underlying deployment names or connection details. This makes it easy to manage, swap, or update models in one place.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`provider.py`** | This file contains the `LLMProvider` class. The class is initialized with the application `Settings` and creates instances of the various Azure OpenAI clients (`AzureChatOpenAI` for chat, `AzureOpenAIEmbeddings` for embeddings). It holds a dictionary of available models and exposes a `get_llm()` method that services (`QueryService`, `IngestService`) can call to retrieve a pre-configured model instance. This encapsulates all LLM-related configuration and instantiation logic. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
