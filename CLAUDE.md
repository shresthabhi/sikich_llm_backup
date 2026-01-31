# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Sikich Assistant** is an enterprise RAG (Retrieval-Augmented Generation) system built on Microsoft Azure. It enables document ingestion, semantic search, AI-powered Q&A with source attribution, and document generation from templates.

## Build & Run Commands

```bash
# Activate virtual environment
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run the Streamlit application
streamlit run app.py

# Test document generation
python test_document_generation.py
```

## Architecture

### Data Flow
```
User Upload → SHA-256 Hash → Dedup Check → Azure Blob Storage →
Multi-Format Loading → Chunking (1000 chars) → Vector Embeddings →
Azure AI Search → Query → Similarity Search → LLM Generation →
Answer + Sources
```

### Key Components

| Component | File | Purpose |
|-----------|------|---------|
| UI Layer | `app.py` | Streamlit interface (NO business logic) |
| Orchestrator | `core/orchestrator.py` | Facade delegating to services |
| Services | `core/services/` | Business logic (ingest, query, file, document) |
| Repositories | `core/repositories/` | Data access abstractions + Azure implementations |
| Config | `core/config/settings.py` | Centralized configuration |
| Agent | `core/agent/agent_executor.py` | LangGraph workflow for multi-step reasoning |
| Tools | `core/agent/tools.py` | 8 tools: search, list, compare, summarize, generate, extract_sow_variables |
| Prompts | `core/agent/prompts.py` | Agent system prompts |
| Metadata | `core/repositories/metadata_manager.py` | Azure Table Storage operations |
| File Processing | `core/processing/file_processor.py` | Multi-format document loading |
| Deduplication | `core/processing/deduplication.py` | SHA-256 hash and duplicate detection |
| Logger | `core/utils/logger.py` | Centralized rotating file + console logging |
| Doc Generation | `core/document_generation/` | Template-based document creation |

### Agent System

The agent uses LangGraph with a state machine pattern:
- Max 5 tool calls per query (loop prevention)
- Tools are registered via `set_orchestrator()` in tools.py
- Chat history passed as last 10 messages for context continuity

## Environment Variables (.env)

```
AZURE_OPENAI_API_KEY, AZURE_OPENAI_ENDPOINT
AZURE_OPENAI_CHAT_DEPLOYMENT, AZURE_OPENAI_EMBEDDING_DEPLOYMENT
AZURE_SEARCH_ENDPOINT, AZURE_SEARCH_KEY, AZURE_SEARCH_INDEX_NAME
AZURE_STORAGE_CONNECTION_STRING, AZURE_STORAGE_CONTAINER
AZURE_METADATA_TABLE_NAME
SIKICH_LOG_LEVEL (optional: DEBUG, INFO, WARNING, ERROR)
```

## Known Issues and Fixes

### Context Loss in Conversations
The agent may lose context between turns. The fix implemented passes `chat_history` to `ask_agent()` which includes last 10 messages. If issues persist, check:
- `app.py` line ~397: Ensure `chat_history=st.session_state.messages` is passed
- `core/agent/agent_executor.py` invoke method: Confirm history is converted to LangChain message format

### SOW Generation Not Using Reference Documents
When user says "create SOW like X", the agent should:
1. Call `extract_sow_variables` tool first
2. Show extracted values to user
3. Only ask for changes (new client name, modifications)

If agent keeps asking for all details, the issue is in prompt adherence. The instructions are in `AGENT_SYSTEM_PROMPT` in `core/agent/prompts.py`.

## Code Patterns

### Adding a New Agent Tool
1. Create Pydantic input schema in `core/agent/tools.py`:
```python
class MyToolInput(BaseModel):
    param: str = Field(description="...")
```
2. Create tool function with decorator:
```python
@tool(args_schema=MyToolInput)
def my_tool(param: str) -> Dict[str, Any]:
    orchestrator = get_orchestrator()
    # implementation
    return result
```
3. Add to `ALL_TOOLS` list at bottom of file
4. Update `AGENT_SYSTEM_PROMPT` in prompts.py to document the tool

### File Processing Pipeline
New format support goes in `core/processing/file_processor.py` using LangChain loaders from `langchain_community.document_loaders`.

### Document Generation Templates
- Schema: `templates/schemas/*.json`
- Template files: `templates/docx/*.docx`
- Generator: `core/document_generation/document_generator.py`

## Azure Services Used

- **Azure OpenAI**: Embeddings (text-embedding-3-large) + Chat (gpt-4)
- **Azure AI Search**: Vector database
- **Azure Blob Storage**: Document storage
- **Azure Table Storage**: File metadata

## Logging

Logs written to `logs/sikich_rag_YYYYMMDD.log`. Use `SIKICH_LOG_LEVEL=DEBUG` for verbose output.
