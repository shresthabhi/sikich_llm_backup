[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Logic Diagram: RAGAgent

This diagram details the structure of the `RAGAgent` class, which implements a multi-step reasoning agent using the LangGraph framework.

```mermaid
classDiagram
    direction TB
    
    class RAGAgent {
        <<Agent Executor>>
        -AzureChatOpenAI llm
        -StateGraph graph
        +MAX_TOOL_CALLS = 5
        
        +__init__(llm, orchestrator) void
        +invoke(query, history) tuple
        -stream(query) generator
        #_build_graph() StateGraph
        #_agent_node(state) dict
        #_should_continue(state) str
        #_extract_response(state) tuple
    }

    class StateGraph {
        <<LangGraph>>
        +add_node()
        +add_edge()
        +add_conditional_edges()
        +compile()
        +invoke(state)
        +stream(state)
    }

    class AgentState {
        <<TypedDict>>
        +messages: list
        +tool_calls_count: int
        +sources: list
    }
    
    class "ALL_TOOLS" as Tools {
        <<Tool List>>
    }

    RAGAgent ..> AgentState : Uses as state
    RAGAgent *-- StateGraph : Builds & Owns
    RAGAgent ..> Tools : Binds to LLM
```

### Class Description

The `RAGAgent` class is a sophisticated component that constructs and executes a conversational agent capable of using tools to answer complex questions.

-   **Dependencies**: It requires a powerful "smart" LLM instance and a reference to the main `orchestrator` (which it passes to the tools so they can access the application's services).

-   **Initialization (`__init__`)**:
    -   The constructor binds a list of predefined `tools` to the LLM, making the model aware of the functions it can call.
    -   It calls the internal `_build_graph` method to construct and compile the agent's reasoning loop as a `StateGraph`.

-   **Graph Construction (`_build_graph`)**: This is the core setup logic. It defines a state machine with nodes and edges:
    -   **Nodes**: It defines a main `agent` node (which calls the LLM) and a `tools` node (which executes function calls requested by the LLM).
    -   **Edges**: It defines the control flow. After the `agent` node runs, a conditional edge (`_should_continue`) checks if the LLM requested a tool.
        -   If YES, flow proceeds to the `tools` node.
        -   If NO, the graph execution ends.
        -   After the `tools` node runs, the flow always returns to the `agent` node so the agent can evaluate the tool's output.

-   **Execution (`invoke`)**:
    -   This is the primary public method for running the agent.
    -   It formats the user's query and chat history into a list of messages.
    -   It creates an initial `AgentState`.
    -   It calls `self.graph.invoke()` to run the state machine until it reaches an `END` state.
    -   It calls `_extract_response` to parse the final answer and list of sources from the final state.

-   **State Management**: The agent's execution is entirely managed by the `AgentState` object, which is passed between and updated by the nodes in the graph.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
