# Optional Services

Three features are optional and gated behind environment variables. If their credentials aren't set, those features are simply disabled — the system continues to work without them.

---

## Business Value at a Glance

| Optional service | Business value when enabled | When to skip |
|---|---|---|
| **Knowledge Graph** (Cosmos DB Gremlin) | Cross-document relationship questions ("which clients use Filevine?", "find similar projects") + powers anonymized chat | Small libraries (<100 docs) where flat search is sufficient |
| **Cohere Reranking** | Higher-quality reranking, faster than LLM reranking, often cheaper at scale | If you don't enable reranking at all, or volume is low enough that LLM reranker is acceptable |
| **Azure Document Intelligence** | Table-aware PDF extraction — turns financial tables, rate cards, schedules into structured data | If your library is mostly text/Word documents with no complex tables |

Each is opt-in: set credentials → feature appears. Remove credentials → feature disappears. No code changes needed for either direction.

Bottom line: these are **buy what you need** features. Each adds capability with a clear cost; deployment can scale up its capabilities as ROI justifies.

---

## Summary

| Feature | Enables When Set | Default Behavior When Unset |
|---|---|---|
| **Knowledge Graph** | Both `COSMOS_GREMLIN_ENDPOINT` and `COSMOS_GREMLIN_KEY` | Graph features disabled; no graph tools available to agent |
| **Cohere Reranking** | `COHERE_API_KEY` | Falls back to LLM-based reranker when `RETRIEVAL_RERANKING_ENABLED=true` |
| **Azure Document Intelligence** | Both `AZURE_DOC_INTELLIGENCE_ENDPOINT` and `AZURE_DOC_INTELLIGENCE_KEY` | PDF parsing uses PyPDF only (text-only, no table-aware extraction) |

Each is checked via a property in `settings.py`:

```python
settings.graph_enabled            # line 118
settings.cohere_enabled           # line 130
settings.doc_intelligence_enabled # line 125
```

---

## 1. Knowledge Graph (Cosmos DB Gremlin)

### What it enables
When configured, new uploads automatically extract entities and relationships into a Cosmos DB graph. The agent gains access to graph tools:

- `run_graph_query` — raw Gremlin traversals
- `get_client_overview` — one client's docs/projects/technologies
- `find_similar_projects` — find projects using a given technology

The agent's prompt includes `PROMPT_GRAPH` section when the graph is enabled.

### Env vars
```env
COSMOS_GREMLIN_ENDPOINT=wss://<your-cosmos>.gremlin.cosmos.azure.com:443/
COSMOS_GREMLIN_KEY=<primary-key>
COSMOS_GREMLIN_DATABASE=sikich-graph-db          # default
COSMOS_GREMLIN_GRAPH=documents                    # default
COSMOS_GREMLIN_ANON_GRAPH=anonymized_documents    # default
```

Only the first two are required; the last three have working defaults.

### What happens during upload with graph enabled
1. Document text chunks are processed
2. `graph_extractor.py` sends chunks to the LLM to extract entities and relationships
3. Entities are written as Gremlin vertices (Client, Project, Technology, Document)
4. Relationships are written as edges (HAS_DOCUMENT, DESCRIBES_PROJECT, HAS_PROJECT, USES_TECHNOLOGY, etc.)

### Cost and latency
- Graph population uses LLM calls (smart model) during ingestion
- Typically adds 10–30s per document depending on size
- Additional Cosmos DB costs (RU/s based on pricing tier)

### How to verify
Once configured, check the `/api/graph/overview` endpoint — should return node counts. If `graph_enabled` is false at startup, this endpoint returns an empty response.

### How to disable temporarily
Comment out or remove `COSMOS_GREMLIN_ENDPOINT` and `COSMOS_GREMLIN_KEY` in `.env`:
```env
# COSMOS_GREMLIN_ENDPOINT=...
# COSMOS_GREMLIN_KEY=...
```
Restart. Graph tools become unavailable to the agent; existing graph data stays in Cosmos.

---

## 2. Cohere Reranking

### What it enables
When `COHERE_API_KEY` is set AND `RETRIEVAL_RERANKING_ENABLED=true`, candidate search results are reranked using Cohere's purpose-built rerank model instead of an LLM call.

### Env vars
```env
COHERE_API_KEY=<your-cohere-key>
COHERE_RERANK_MODEL=rerank-english-v3.0   # default
```

### Why Cohere instead of LLM reranking
| Reranker | Cost | Speed | Quality |
|---|---|---|---|
| **Cohere** | Low per-rerank | Fast (~100–200ms) | High (model specifically trained for reranking) |
| **LLM fallback** (uses `AZURE_OPENAI_CHAT_DEPLOYMENT_FAST`) | Higher (tokens) | Slower (~300–800ms) | Moderate |

Cohere is recommended whenever reranking is on.

### Precondition: reranking must be enabled
Setting `COHERE_API_KEY` alone does nothing. You must also set:
```env
RETRIEVAL_RERANKING_ENABLED=true
```
Otherwise Cohere is configured but never called.

### How to verify
Logs (at `SIKICH_LOG_LEVEL=DEBUG`) show which reranker is in use:
- `"Using CohereReranker"` → Cohere is active
- `"Using LLMReranker"` → LLM fallback

### When not to use Cohere
- You don't have a Cohere account / API budget
- LLM reranker quality is sufficient for your use case
- You want to rely only on Azure OpenAI (single-vendor policy)

---

## 3. Azure Document Intelligence

### What it enables
Table-aware PDF extraction. Without it, PDFs are parsed by PyPDF, which produces plain text and can mangle tables. With Document Intelligence, tables are extracted as structured content that preserves rows and columns.

### Env vars
```env
AZURE_DOC_INTELLIGENCE_ENDPOINT=https://<your-region>.api.cognitive.microsoft.com/
AZURE_DOC_INTELLIGENCE_KEY=<your-key>
```

### When it matters
Enable this if your documents include:
- Rate cards (SOWs with hourly rate tables)
- Financial statements (P&L, balance sheets)
- Price lists / product catalogs
- Meeting minutes with attendance tables
- Any PDF where table structure matters for Q&A

### When it's not needed
- Plain prose documents (reports, memos, emails)
- DOCX/TXT/XLSX files (Document Intelligence is PDF-specific in this system)

### Cost and latency
- Adds an Azure Document Intelligence API call per PDF at ingestion
- Typically adds 5–15s per PDF depending on page count
- Document Intelligence pricing is per-page; check Azure pricing calculator

### How to verify
If a PDF is uploaded with Document Intelligence enabled, its `processing_versions` metadata will include a key like `"pdf_extraction": "doc_intelligence_v1"`. With PyPDF only, you'd see `"pdf_extraction": "pypdf"` or similar.

### Cohere-like fallback behavior
If credentials are invalid at runtime, the system logs the error and falls back to PyPDF. So setting invalid credentials won't crash ingestion — it just silently degrades.

---

## Compatibility Matrix

Can all three be enabled together? Yes. They're independent.

| Config | Graph | Rerank | DocIntel |
|---|---|---|---|
| All off (minimum) | ❌ | ❌ | ❌ |
| Graph only | | ❌ | ❌ |
| Production quality | | (Cohere) | |
| Budget mode | ❌ | ❌ | ❌ |

---

## Enabling All Three at Once

```env
# Knowledge graph
COSMOS_GREMLIN_ENDPOINT=wss://...
COSMOS_GREMLIN_KEY=...

# Cohere reranking
RETRIEVAL_RERANKING_ENABLED=true
COHERE_API_KEY=...

# Document Intelligence
AZURE_DOC_INTELLIGENCE_ENDPOINT=https://...
AZURE_DOC_INTELLIGENCE_KEY=...
```

Restart backend. No further configuration needed — the system auto-detects each.

---

## What About Disabling One Temporarily?

Comment out the specific env vars:
```env
# COHERE_API_KEY=...         # Disable Cohere
# AZURE_DOC_INTELLIGENCE_KEY=... # Disable DocIntel
```

Then restart. The system gracefully falls back:
- No Cohere key → LLM reranker (if reranking enabled)
- No DocIntel → PyPDF for PDFs
- No graph credentials → graph tools unavailable to agent
