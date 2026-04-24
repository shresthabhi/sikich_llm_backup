# Configuration & Settings Guide

This guide documents **every setting that can actually be changed** in the Sikich Assistant. Each setting listed here maps to real code — no fictional options.

> **How the system is configured**: All behavioral settings are controlled via **environment variables** in a `.env` file at the project root. AI behavior is controlled via **prompt strings** in Python source files.

### Why these settings matter to the business

Configuration is the lever for balancing **cost, speed, quality, and compliance** against each other:

- **Cost levers**: `MAX_TOOL_CALLS`, smart vs. fast deployments, retrieval candidate count, reranking on/off
- **Quality levers**: reranking, query rewriting, top-K, smart-LLM choice, prompt edits
- **Speed levers**: hybrid search, fast-LLM choice, log verbosity
- **Compliance levers**: anonymization toggle, name tables, anonymized graph, audit logging

Tuning these doesn't require code changes — most are env-var edits + a backend restart.

---

## Where Settings Live

```
Project_v1/
├── .env                                ← Environment variables (all behavior toggles,
│                                         limits, API keys, feature flags)
│
├── core/config/settings.py             ← Reads .env and hardcoded constants
│                                         (chunk_size=1000, chunk_overlap=150)
│
├── core/agent/prompts.py               ← Agent system prompts (behavior rules)
│
├── core/retrieval/query_rewriter.py    ← Query rewriting prompt
├── core/retrieval/reranker.py          ← Reranking prompt
├── core/processing/graph_extractor.py  ← Graph entity extraction prompt
├── core/document_generation/
│   ├── template_analyzer.py            ← Template variable detection prompt
│   └── variable_collector.py           ← Variable extraction prompt
│
├── templates/
│   ├── schemas/*.json                  ← Template variable schemas
│   └── docx/*.docx                     ← DOCX template files
│
└── api/config.py                       ← API-level settings (CORS, debug)
```

---

## What's Configurable vs. Hardcoded

### Configurable via `.env`
- Azure service credentials and endpoints
- LLM deployment names (smart/fast)
- LLM temperature
- Retrieval tuning (top-K, candidate count, hybrid search, query rewriting, reranking toggles)
- Anonymization (on/off, SpaCy model, name table names, LLM extraction toggle)
- Enrichment text limits (summary chars, entity extraction chars)
- Logging level, agent trace verbosity
- Graph database connection (optional)
- Cohere reranker key (optional)
- Azure Document Intelligence (optional, for table-heavy PDFs)
- API CORS origins, debug mode

### ✏️ Configurable by editing Python files (no restart-free toggle)
- Agent system prompts (PROMPT_BASE, PROMPT_SEARCH, PROMPT_GENERATE, etc.)
- Tool descriptions (shown to the agent)
- Anonymized mode rules (how AI behaves in anonymized mode)
- Specialized prompts (query rewriter, reranker, graph extractor)
- Templates (add/remove/modify DOCX + schema pairs)

### ❌ Hardcoded (cannot be changed via config)
- `chunk_size = 1000` (in `core/config/settings.py:38`)
- `chunk_overlap = 150` (in `core/config/settings.py:39`)
- `azure_openai_api_version = "2024-02-01"` (in `core/config/settings.py:25`)
- `n_variants = 3` — number of query variants generated (in `core/retrieval/query_rewriter.py`)
- `templates_dir = "templates"` (in `core/config/settings.py:89`)
- `MAX_TOOL_CALLS` default max iterations ceiling — though configurable, changing via env requires understanding agent loop behavior

To change hardcoded values, you must edit the Python file directly.

---

## Guide Index

### Environment-variable guides (most common)

| Guide | What it covers |
|---|---|
| [Environment Variables Reference](environment_variables.md) | Complete list of every `.env` variable, defaults, and what it controls |
| [Retrieval & Search Tuning](retrieval_tuning.md) | `RETRIEVAL_*` vars — hybrid search, query rewriting, reranking, top-K |
| [Anonymization Configuration](anonymization_configuration.md) | `ANONYMIZATION_*` vars + name tables in Azure Table Storage |
| [Enrichment Limits](enrichment_limits.md) | How much text is sent to the LLM for summaries and entity extraction |
| [Optional Services](optional_services.md) | Graph database, Cohere, Document Intelligence — when/how to enable |
| [Logging & Observability](logging_and_observability.md) | `SIKICH_LOG_LEVEL`, `AGENT_TRACE_LEVEL` |

### Prompt and behavior guides

| Guide | What it covers |
|---|---|
| [Agent Prompt Customization](prompt_customization.md) | How to edit the agent's instruction prompts — what each section does and how changes affect behavior |
| [Template Configuration](template_configuration.md) | What templates exist, where they live, and how to add a new one |

---

## Change Workflow (All .env Changes)

```mermaid
flowchart LR
    A["Edit .env file"] --> B["Restart FastAPI backend<br/>(uvicorn reload or redeploy)"]
    B --> C["Verify: check /api/health"]
    C --> D["Test: ask a question or<br/>upload a file"]
    D --> E{"Behaves as expected?"}
    E -->|"Yes"| F["Done"]
    E -->|"No"| G["Revert .env change<br/>restart again"]
```

**Important**: `.env` changes require a backend restart. The running process reads env vars once at startup.

---

## Change Workflow (Prompt Changes)

```mermaid
flowchart LR
    A["Edit Python file<br/>(e.g., core/agent/prompts.py)"] --> B["Save file"]
    B --> C["Restart backend"]
    C --> D["Test: ask questions that<br/>exercise the changed prompt section"]
    D --> E{"Agent behaves correctly?"}
    E -->|"Yes"| F["Commit change to git"]
    E -->|"No"| G["Revert edit, restart again"]
```

**Important**: Prompt changes require backend restart. There is no hot-reload.

---

## What Is NOT Configurable (Common Misconceptions)

The Sikich Assistant does **not** currently support:

- A `config.json` or `search_config.json` file — there is no JSON-based configuration
- Per-user preferences (no user settings API)
- A settings UI in the frontend for admins
- Ranking weight sliders (semantic vs. keyword weights) — Azure AI Search handles this internally
- Caching TTL configuration (no result cache exists)
- Query expansion dictionaries (rewriter generates variants at runtime, uses no static list)
- Keyword boosting tables
- Metadata field weights

Any documentation claiming these exist is wrong — including my earlier drafts.

---

## Getting Help

- **Don't know which env var does what?** → [Environment Variables Reference](environment_variables.md)
- **Search results are off?** → [Retrieval & Search Tuning](retrieval_tuning.md)
- **Want to change how the agent speaks or behaves?** → [Agent Prompt Customization](prompt_customization.md)
- **Adding or changing a document template?** → [Template Configuration](template_configuration.md)
