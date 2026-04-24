# Environment Variables Reference

Complete reference for every environment variable the Sikich Assistant reads. Each entry is verified against `core/config/settings.py` and `api/config.py`.

> **File location**: `.env` at the project root (same level as `requirements.txt`).
> **Restart required**: Yes — the backend reads env vars only at startup.

### Why this matters to the business

Environment variables are the **non-developer-friendly control panel** for the entire assistant. Each variable below is a lever you can pull to:

- **Reduce costs** without redeploying code (trim `MAX_TOOL_CALLS`, cap candidate counts)
- **Increase quality** for high-stakes queries (enable reranking, raise `TOP_K`)
- **Adapt to compliance changes** (toggle anonymization, switch name tables)
- **Migrate Azure resources** (swap endpoints / keys / deployments without rebuilding)
- **Enable optional services** (Cohere, Document Intelligence, knowledge graph) only when ROI justifies them

Treat this file as the operations runbook for tuning the system at the business level.

---

## How to Read This Reference

| Column | Meaning |
|---|---|
| **Variable** | The exact env var name (case-sensitive) |
| **Default** | Value used if the variable is unset. *Required* means startup fails without it. |
| **What It Controls** | The behavior impact |
| **Code Reference** | File and line where it's read |

---

## 1. Azure OpenAI (Required)

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `AZURE_OPENAI_ENDPOINT` | *Required* | Azure OpenAI service URL | `settings.py:20` |
| `AZURE_OPENAI_API_KEY` | *Required* | Authentication key | `settings.py:21` |
| `AZURE_OPENAI_CHAT_DEPLOYMENT_SMART` | `"gpt-4"` | Deployment name used for complex tasks (summaries, entity extraction, agent reasoning) | `settings.py:22` |
| `AZURE_OPENAI_CHAT_DEPLOYMENT_FAST` | `"gpt-35-turbo"` | Deployment name used for lightweight tasks (query rewriting, LLM reranking) | `settings.py:23` |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | *Required* | Deployment name for text embeddings (used for semantic search indexing) | `settings.py:24` |

**Note**: `azure_openai_api_version` is hardcoded to `"2024-02-01"` and cannot be changed via env.

---

## 2. Azure AI Search (Required)

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `AZURE_SEARCH_ENDPOINT` | *Required* | Azure AI Search service URL | `settings.py:28` |
| `AZURE_SEARCH_KEY` | *Required* | Authentication key | `settings.py:29` |
| `AZURE_SEARCH_INDEX_NAME` | *Required* | Name of the vector index storing document chunks | `settings.py:30` |

---

## 3. Azure Storage (Required)

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `AZURE_STORAGE_CONNECTION_STRING` | *Required* | Blob + Table Storage connection string | `settings.py:33` |
| `AZURE_STORAGE_CONTAINER` | `"landing"` | Blob container name where uploaded files are stored | `settings.py:34` |
| `AZURE_METADATA_TABLE_NAME` | `"file_metadata"` | Azure Table Storage table for file metadata records | `settings.py:35` |

---

## 4. LLM Behavior

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `LLM_TEMPERATURE` | `0` | LLM randomness. `0` = deterministic (same answer for same question). Higher values (up to 2) introduce creativity but risk inconsistency. | `settings.py:42` |
| `MAX_TOOL_CALLS` | `5` | Maximum tool invocations the agent is allowed per query. Protects against infinite loops. Raising this allows more thorough answers but increases cost and latency. | `settings.py:43` |

**Impact of raising `MAX_TOOL_CALLS`**:
- Agent can do more thorough multi-step reasoning (e.g., search 5 documents then compare)
- ❌ Each tool call is an LLM round-trip — raising to 10 roughly doubles max cost per query
- ❌ Slower responses for complex queries

---

## 5. Logging & Observability

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `SIKICH_LOG_LEVEL` | `"INFO"` | Logger verbosity. Options: `DEBUG`, `INFO`, `WARNING`, `ERROR`. Logs go to `logs/sikich_rag_YYYYMMDD.log`. | `settings.py:46` |
| `AGENT_TRACE_LEVEL` | `"full"` | How much agent reasoning detail is included in API responses. Options: `"full"` (all tool calls + reasoning), `"concise"` (final answer + sources only), `"none"` (final answer only). | `settings.py:49–51` |

---

## 6. Cosmos DB Gremlin — Knowledge Graph (Optional)

Graph features are **enabled only when both `COSMOS_GREMLIN_ENDPOINT` and `COSMOS_GREMLIN_KEY` are set**. See `settings.graph_enabled` property (`settings.py:118`).

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `COSMOS_GREMLIN_ENDPOINT` | *Optional* | Gremlin endpoint URL. If unset, graph features are disabled. | `settings.py:54` |
| `COSMOS_GREMLIN_KEY` | *Optional* | Authentication key. Required if ENDPOINT is set. | `settings.py:55` |
| `COSMOS_GREMLIN_DATABASE` | `"sikich-graph-db"` | Cosmos database name | `settings.py:56` |
| `COSMOS_GREMLIN_GRAPH` | `"documents"` | Graph name for standard (non-anonymized) mode | `settings.py:57` |
| `COSMOS_GREMLIN_ANON_GRAPH` | `"anonymized_documents"` | Graph name for anonymized mode | `settings.py:58` |

---

## 7. Anonymization

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `ANONYMIZATION_ENABLED` | `"true"` | Master toggle for the anonymization pipeline. When `true`, sensitive data is stripped from content before indexing in the anonymized graph. | `settings.py:61` |
| `SPACY_MODEL` | `"en_core_web_lg"` | SpaCy NER model used for entity detection. Other options require separate install (e.g., `en_core_web_md` for lighter memory). | `settings.py:62` |
| `ANONYMIZATION_LLM_EXTRACTION_ENABLED` | `"false"` | If `true`, supplements SpaCy NER with LLM-powered name extraction. More accurate but slower and costs tokens. | `settings.py:67` |
| `KNOWN_NAMES_TABLE` | `"knownclientnames"` | Table Storage table of trusted client names (preserved, not redacted) | `settings.py:63` |
| `REDACT_NAMES_TABLE` | `"redactnames"` | Table Storage table of names to always redact globally | `settings.py:64` |
| `DNR_NAMES_TABLE` | `"donotredactnames"` | Table Storage table of names to NEVER redact (exceptions) | `settings.py:65` |
| `ANONYMIZATION_MAPPING_TABLE` | `"anonymizationmappings"` | Table Storage table that stores `[ENTITY_xxx] → original` mappings for reversal/audit | `settings.py:66` |
| `JOB_HISTORY_TABLE` | `"jobhistory"` | Table Storage table that tracks ingestion job runs | `settings.py:68` |

See [Anonymization Configuration](anonymization_configuration.md) for deeper guidance on managing the name tables.

---

## 8. Retrieval & Search

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `RETRIEVAL_HYBRID_SEARCH_ENABLED` | `"true"` | When `true`, combines vector similarity + BM25 keyword search. When `false`, vector-only. | `settings.py:72` |
| `RETRIEVAL_QUERY_REWRITING_ENABLED` | `"true"` | When `true`, the system generates 3 query variants and searches all of them for broader recall. | `settings.py:71` |
| `RETRIEVAL_RERANKING_ENABLED` | `"false"` | When `true`, retrieved candidates are reranked by relevance (using Cohere if `COHERE_API_KEY` is set, otherwise LLM). | `settings.py:73` |
| `RETRIEVAL_CANDIDATE_COUNT` | `50` | How many chunks to retrieve before reranking. Ignored when reranking is off. | `settings.py:74` |
| `RETRIEVAL_TOP_K` | `10` | Final number of chunks passed to the agent after reranking/filtering. | `settings.py:75` |

See [Retrieval & Search Tuning](retrieval_tuning.md) for detailed tuning guidance.

---

## 9. Enrichment Text Limits

The system truncates document content before sending to the LLM for enrichment. These control the cutoffs.

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `ENTITY_EXTRACTION_CHARS` | `20000` | Max characters of document text sent to the LLM when extracting entities | `settings.py:78` |
| `SUMMARY_SHORT_CHARS` | `8000` | Max characters used to generate the short summary | `settings.py:79` |
| `SUMMARY_LONG_CHARS` | `16000` | Max characters used to generate the long summary | `settings.py:80` |

**Why truncate?** LLM context windows are limited, and longer inputs cost more tokens. These limits protect cost and latency on very long documents.

**When to raise**: If summaries consistently miss content from later sections of long documents. Raising `SUMMARY_LONG_CHARS` to `32000` on GPT-4 is safe; above that, check your model's context window.

---

## 10. Cohere Reranker (Optional)

When `COHERE_API_KEY` is set, the system uses Cohere for reranking instead of the built-in LLM reranker. Typically higher quality and faster than LLM reranking.

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `COHERE_API_KEY` | *Optional* | Cohere API key. Presence enables Cohere reranking. | `settings.py:81` |
| `COHERE_RERANK_MODEL` | `"rerank-english-v3.0"` | Cohere rerank model to use | `settings.py:82` |

**Precondition**: `RETRIEVAL_RERANKING_ENABLED=true` must also be set. Otherwise Cohere is configured but unused.

---

## 11. Azure Document Intelligence (Optional)

Enables table-aware PDF extraction for documents with complex layouts and tables. Without it, PDF parsing uses PyPDF (text-only).

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `AZURE_DOC_INTELLIGENCE_ENDPOINT` | *Optional* | Service endpoint URL | `settings.py:85` |
| `AZURE_DOC_INTELLIGENCE_KEY` | *Optional* | Authentication key | `settings.py:86` |

Enabled only when both are set. See `settings.doc_intelligence_enabled` property (`settings.py:125`).

---

## 12. Document Generation

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `DOCGEN_TEMPLATES_TABLE` | `"docgentemplates"` | Table Storage table holding template metadata (used for template listing/discovery) | `settings.py:90` |

**Note**: The templates directory itself is hardcoded to `"templates"` (`settings.py:89`). See [Template Configuration](template_configuration.md) for template management.

---

## 13. API Layer

| Variable | Default | What It Controls | Code Reference |
|---|---|---|---|
| `API_CORS_ORIGINS` | `"*"` | Comma-separated list of allowed origins. Example: `"https://app.example.com,https://admin.example.com"`. `"*"` allows any origin (safe for local dev, risky in production). | `api/config.py:8` |
| `API_DEBUG` | `"false"` | Enables FastAPI debug mode. Shows full error tracebacks in responses — leave off in production. | `api/config.py:12` |

---

## Quick Reference: Common Scenarios

### "I want more thorough search results"
```env
RETRIEVAL_RERANKING_ENABLED=true
RETRIEVAL_TOP_K=15
```
Restart backend. Expect slightly slower responses, better relevance.

### "I want the agent to do more research per question"
```env
MAX_TOOL_CALLS=8
```
Restart backend. Expect up to ~60% higher cost for complex queries.

### "I want cleaner API responses (hide tool trace)"
```env
AGENT_TRACE_LEVEL=concise
```
Restart backend. Frontend will still show sources, just less internal reasoning.

### "I want to see what the agent is thinking during debugging"
```env
SIKICH_LOG_LEVEL=DEBUG
AGENT_TRACE_LEVEL=full
```
Restart backend. Expect large log files.

### "I want to disable anonymization (internal/trusted use only)"
```env
ANONYMIZATION_ENABLED=false
```
Restart backend. **Warning**: anonymized graph will not be populated on new uploads.

---

## Settings Not Configurable Here

These require editing Python source, not `.env`:

| Setting | Hardcoded Value | File |
|---|---|---|
| Chunk size | `1000` chars | `core/config/settings.py:38` |
| Chunk overlap | `150` chars | `core/config/settings.py:39` |
| Azure OpenAI API version | `"2024-02-01"` | `core/config/settings.py:25` |
| Query rewrite variant count | `3` | `core/retrieval/query_rewriter.py` |
| Templates directory | `"templates"` | `core/config/settings.py:89` |

Agent prompts are also not configurable via env — see [Agent Prompt Customization](prompt_customization.md).
