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

The `agent` directory encapsulates the logic for the advanced, conversational RAG agent. This agent, built using the LangGraph framework, can perform multi-step reasoning to answer complex questions that go beyond simple semantic search. It functions as a "system within a system," with its own internal state, tools, and reasoning loop. Its primary role is to provide a more powerful and flexible query engine than the standard RAG pipeline, capable of answering questions like "Compare the budgets in document A and document B" or "Generate a new SOW similar to this reference document."

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`prompts.py`** | Contains `AGENT_SYSTEM_PROMPT` and `AGENT_SYSTEM_PROMPT_CONCISE`. These define the agent's generic persona (document research assistant for consulting teams — no hardcoded product or client names), the 14-tool reference list, Completeness and Coverage Rules, and a 9-step document generation workflow. |
| **`tools.py`** | Defines the 14 `@tool` functions, their Pydantic input schemas, and the `ALL_TOOLS` list. Also provides the global `set_orchestrator()` / `get_orchestrator()` registry pattern used by tools to access Azure services without circular imports. |
| **`agent_executor.py`** | Defines and compiles the LangGraph `StateGraph`. Contains the `RAGAgent` class with its `invoke(query, history)` method, the `AgentState` TypedDict, and the `MAX_TOOL_CALLS = 5` limit. |

---

## Tool Inventory (14 tools)

| # | Tool Name | Input Schema | Key Behaviour |
| :--- | :--- | :--- | :--- |
| 1 | `search_documents` | `SearchDocsInput` | Semantic/hybrid search. `exhaustive=True` overrides k→20. Uses `advanced_retriever` if available. Returns `exhaustive_mode` in result dict. |
| 2 | `list_files` | `ListFilesInput` | Lists all files; optional tag filter. |
| 3 | `get_file_info` | `GetFileInfoInput` | Full metadata for one file (by filename or hash). |
| 4 | `compare_documents` | `CompareDocsInput` | Retrieves chunks from 2-5 specified files; calls LLM for a structured markdown comparison table. |
| 5 | `summarize_document` | `SummarizeDocInput` | Fresh LLM summary (`brief`, `detailed`, or `bullets`). Slow — uses LLM call. |
| 6 | `list_templates` | `ListTemplatesInput` | Lists available DOCX templates from `TemplateManager`. |
| 7 | `generate_document` | `GenerateDocumentInput` | Generates a DOCX from a template + variables dict; stores metadata; returns download URL. |
| 8 | `extract_sow_variables` | `ExtractSOWVariablesInput` | Extracts template variables from a reference doc. `focus_area` parameter controls extraction schema AND the retrieval search query. |
| 9 | `extract_document_structure` | `ExtractDocumentStructureInput` | **NEW** Reads H1/H2/H3 metadata from SmartChunker chunks in Azure AI Search. No LLM call. Returns `outline` string and `has_structure` flag. |
| 10 | `get_precomputed_summary` | `GetPrecomputedSummaryInput` | Cached summary from metadata — fast, no LLM call. |
| 11 | `run_graph_query` | `RunGraphQueryInput` | Raw Gremlin traversal against Cosmos DB. |
| 12 | `get_client_overview` | `ClientOverviewInput` | All docs/projects/tech for a client via graph. |
| 13 | `find_similar_projects` | `FindSimilarProjectsInput` | Projects using a specific technology via graph. |
| 14 | `get_collection_insights` | _(no schema)_ | Collection-level analysis: technology counts, client coverage, missing summaries, narrative via LLM. |

---

## Pydantic Input Schemas — Key Fields

```mermaid
classDiagram
    class SearchDocsInput {
        +str query
        +int k = 5
        +Optional[str] file_filter
        +bool exhaustive = False
    }

    class ExtractSOWVariablesInput {
        +str filename
        +str focus_area = "billing and scope"
    }

    class ExtractDocumentStructureInput {
        +str filename
        +bool include_content_preview = False
    }

    class GenerateDocumentInput {
        +str template_id
        +Dict variables
        +str output_format = "docx"
    }
```

---

## `search_documents` — `exhaustive` Flag

When `exhaustive=True`, the tool sets `effective_k = 20` regardless of the `k` parameter. This is the agent's one-flag way to maximize coverage for "list all" queries without needing to guess the right k value. The return dict includes `'exhaustive_mode': exhaustive` so the agent can see which mode was used. The `AGENT_SYSTEM_PROMPT` instructs the agent to set `exhaustive=True` on all coverage queries and call `search_documents` 2-3 times with different angle queries for maximum recall.

## `extract_sow_variables` — `focus_area` Parameter

The `focus_area` parameter controls two things simultaneously:
1. **The retrieval search query**: The vector search sent to find relevant chunks is tailored per focus area (e.g., `"billing and scope"` sends `"services hours roles rates client scope deliverables in {filename}"`). A wrong `focus_area` may retrieve off-topic chunks before extraction even starts.
2. **The extraction prompt**: A different JSON schema is requested from the LLM for each focus area.

| `focus_area` | Search query theme | Extracted JSON fields |
| :--- | :--- | :--- |
| `"billing and scope"` (default) | services, hours, roles, rates, scope, deliverables | `application_name`, `service_description`, `services[]`, `total_hours`, `total_cost`, `scope_items[]`, `out_of_scope[]`, `client_responsibilities[]` |
| `"project summary"` | project name, objectives, timeline, stakeholders | `project_name`, `client_name`, `objectives[]`, `timeline`, `milestones[]`, `stakeholders[]` |
| `"financial terms"` | total value, payment, billing rate, milestones | `total_value`, `payment_schedule`, `billing_rate`, `milestones[]`, `currency`, `invoicing_terms` |
| _(any other string)_ | The custom string itself | Generic JSON based on the topic |

## `extract_document_structure` — How It Works

This tool reads document section headers without any LLM call or blob download:

1. **Strategy A (primary)**: Uses `orchestrator.search_client.search("*", select=["id","metadata","content"], top=1000)`, parses the JSON `metadata` field of each result, and filters by `file_hash`. Reuses the same scan pattern as `IngestService._delete_chunks_from_index()`.
2. **Strategy B (fallback)**: If `search_client` is not available, falls back to `orchestrator.vector_store.similarity_search("structure contents sections headings {filename}", k=30)` and reads `H1`/`H2`/`H3` from `doc.metadata`.
3. **Deduplication**: Deduplicates by `(H1, H2, H3)` tuple — avoids listing the same section header once per chunk.
4. **Outline string**: Builds a human-readable string with `#`, `##`, `###` indentation levels.
5. **No-structure case**: Returns `has_structure=False` with a message suggesting reprocessing if no headers are found.

The `AGENT_SYSTEM_PROMPT` includes a CRITICAL note: `extract_document_structure` MUST always be called before `extract_sow_variables` for "generate a document like X" requests.

---

## Agent Prompts — Key Changes in This Session

The `AGENT_SYSTEM_PROMPT` received a full overhaul:

1. **Generic persona**: "You are a document research assistant for consulting teams" — zero hardcoded product/client names remaining.
2. **14-tool list**: Updated to include `extract_document_structure` with description.
3. **Completeness and Coverage Rules** (new section):
   - Call `search_documents` 2-3 times with different angle queries for "list all" queries
   - Set `exhaustive=True` on all coverage queries
   - Always state "Based on N chunks found across M searches..."
   - Explicitly say "There may be additional documents not captured in this search" when coverage may be incomplete
   - Note frequency after listing ("X appears in N of M documents")
   - Use `get_collection_insights` for collection-level frequency analysis
   - When hitting the 5-tool limit, tell the user explicitly rather than silently truncating
4. **9-step doc generation workflow** (was 7-step):
   - Step 1: Search for similar docs
   - Step 2: `extract_document_structure` on best match
   - Step 3: Present outline as checklist to user
   - Step 4: `extract_sow_variables` with appropriate `focus_area`
   - Step 5: Ask only for new client info and changes
   - Step 6: `list_templates`
   - Step 7: `generate_document`
   - Step 8: Provide download URL
5. **Generic placeholders**: All hardcoded product/client names (Filevine, Actionstep, Litify, Staff Augmentation) replaced with `{document name}`, `{client name}`, etc.

---

## Global Orchestrator Registry (`tools.py`)

```python
_orchestrator = None  # module-level singleton

def set_orchestrator(orchestrator): ...  # called by orchestrator at startup
def get_orchestrator(): ...              # called by each tool function at runtime
```

All tool functions call `get_orchestrator()` at the top to get the orchestrator instance. This pattern avoids circular imports between `core/agent/tools.py` and `core/orchestrator.py`.

---

## Related Documentation

- [Core Directory Map](./directory_map.md)
- [RAG Agent Logic](./logic_rag_agent.md) — LangGraph state machine internals
- [Processing Deep Dive](./deep_dive_processing.md) — `SmartChunker` that produces H1/H2/H3 metadata used by `extract_document_structure`
- [Retrieval Deep Dive](./deep_dive_retrieval.md) — `AdvancedRetriever` used by `search_documents`
- [Chat Flow Use Case](../use-cases/chat_flow.md) — end-to-end agent query flow

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
