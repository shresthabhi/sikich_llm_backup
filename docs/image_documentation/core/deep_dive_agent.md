[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `agent`

This document provides a detailed breakdown of the `core/agent` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph core/agent
        direction LR
        A["agent_executor.py"]
        P["prompts.py"]
        T["tools.py"]
    end
    style core/agent fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `agent` directory encapsulates the logic for the advanced, conversational RAG agent. This agent, built using the LangGraph framework, can perform multi-step reasoning to answer complex questions that go beyond simple semantic search. It functions as a "system within a system," with its own internal state, tools, and reasoning loop. Its primary role is to provide a more powerful and flexible query engine than the standard RAG pipeline, capable of answering questions like "Compare the budgets in document A and document B."

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`prompts.py`** | This file contains the prompt templates that define the agent's "personality" and instructions. It tells the agent how to reason, how to use tools, how to format its output, and what to do when it gets stuck. These prompts are critical for steering the agent's behavior. |
| **`tools.py`** | This file defines the functions that the agent is allowed to execute. Each tool is a specific capability, such as "search for documents," "list all files with a specific tag," or "read the content of a file." These tools are the agent's interface to the rest of the application's data and services (often by calling methods on the `FileService` or `QueryService`). |
| **`agent_executor.py`**| This is the heart of the agent. It imports the prompts and tools and wires them together into a compiled `LangGraph` graph. This graph defines the nodes (e.g., "call model," "execute tool") and edges (the decision-making logic) of the agent's reasoning loop. The `RAGAgent` class in this file exposes a simple `invoke` method, hiding the complexity of the underlying graph execution. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
