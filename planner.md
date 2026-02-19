# Plan: Intelligent RAG — Advanced Retrieval + Dynamic Graph Extraction

## Context

Two related improvements to the RAG pipeline:

**Part 1 — Advanced Retrieval**: Replace the naive `similarity_search(query, k=3)` with a full pipeline: LLM query rewriting → hybrid BM25+vector search → LLM re-ranking. Keeps only top 5 "gold" chunks for generation.

**Part 2 — Dynamic Graph Extraction**: The existing graph pipeline extracts only 5 hard-coded fields (`client_name`, `project_name`, `technologies`, `total_value`, `effective_date`) and creates 4 fixed vertex types. Dynamic extraction lets the LLM read each document chunk and extract ANY entities and relationships, then upserts them into the existing Cosmos DB Gremlin graph. This makes the knowledge graph rich and document-driven rather than schema-constrained.

---

## PROPOSAL.md Assessment

The proposal at `abhinav-docs/proposals/2026-02-02_comprehensive_plan/01_improve_rag_performance/PROPOSAL.md` covers three changes:

1. **MarkdownHeaderTextSplitter** — Good idea but risky for currently indexed documents (would require full re-ingestion). Worth doing as a separate task later.
2. **Hybrid Search** — Already included in this plan (Step 2 below).
3. **Better QA Prompt** — Quick win. Including it here (5-minute change to `query_service.py`).

Items 2 and 3 are included in this plan. Item 1 is deferred.

---

## Do Existing Documents Need Reprocessing?

**YES**, for Part 2 only. Dynamic graph extraction is a new `process_name = "dynamic_graph_extraction"`. All existing documents are missing this key in `processing_versions`.

After deploying, trigger via the existing API:
```bash
curl -X POST http://localhost:8000/api/reprocess \
  -H "Content-Type: application/json" \
  -d '{"process_name": "dynamic_graph_extraction", "target_version": "v1"}'
```

For Part 1 (retrieval), no reprocessing is needed — it applies at query time only.

---

## Default Behavior (env var defaults)

| Feature | Default | To enable fully |
|---|---|---|
| Hybrid search | **ON** | Already on — no change needed |
| Query rewriting | OFF | `RETRIEVAL_QUERY_REWRITING_ENABLED=true` |
| Re-ranking | OFF | `RETRIEVAL_RERANKING_ENABLED=true` (uses LLM fallback if no Cohere key) |
| Cohere reranker | OFF | `RETRIEVAL_RERANKING_ENABLED=true` + `COHERE_API_KEY=<key>` |
| Dynamic graph (new docs) | ON (if `graph_enabled`) | Requires `COSMOS_GREMLIN_*` vars set |
| Dynamic graph (existing docs) | Must trigger manually | `POST /api/reprocess {"process_name": "dynamic_graph_extraction", "target_version": "v1"}` |

---

## Implementation Order & Status

| # | File | Change | Status |
|---|---|---|---|
| 1 | `requirements.txt` | Add `cohere>=5.0.0` | ✅ Done |
| 2 | `core/config/settings.py` | Add 7 retrieval settings + `cohere_enabled` property | ✅ Done |
| 3 | `core/retrieval/query_rewriter.py` | **NEW** — QueryRewriter class | ✅ Done |
| 4 | `core/retrieval/reranker.py` | **NEW** — LLMReranker + CohereReranker | ✅ Done |
| 5 | `core/retrieval/advanced_retriever.py` | **NEW** — AdvancedRetriever orchestrator | ✅ Done |
| 6 | `core/retrieval/__init__.py` | **NEW** — module exports | ✅ Done |
| 7 | `core/processing/graph_extractor.py` | **NEW** — DynamicGraphExtractor | ✅ Done |
| 8 | `core/services/ingest_service.py` | Add `_extract_dynamic_graph()` + call in pipeline | ✅ Done |
| 9 | `core/services/reprocessing_service.py` | Add `"dynamic_graph_extraction"` case | ✅ Done |
| 10 | `core/orchestrator.py` | Import retrieval module, `_build_advanced_retriever()`, pass to QueryService | ✅ Done |
| 11 | `core/services/query_service.py` | Add `advanced_retriever` param, `_retrieve()`, update 2 call sites + QA prompt | 🔄 In progress |
| 12 | `core/agent/tools.py` | Update `search_documents` to use `advanced_retriever` | ⏳ Pending |

---

## Part 1: Advanced Retrieval Pipeline

### New Files Created

#### `core/retrieval/__init__.py`
Exports: `QueryRewriter`, `Reranker`, `LLMReranker`, `CohereReranker`, `AdvancedRetriever`

#### `core/retrieval/query_rewriter.py`
- Uses "fast" LLM to generate N alternative queries
- Returns `[original_query] + variants[:n_variants]`
- Falls back to `[original]` on any failure

#### `core/retrieval/reranker.py`
- `Reranker` (abstract base)
- `LLMReranker`: single LLM call, parses JSON index array, returns top-k docs
- `CohereReranker`: calls Cohere Rerank API (deferred `import cohere` for optional dep)

#### `core/retrieval/advanced_retriever.py`
- Orchestrates: query rewriting → hybrid search → dedup → re-ranking
- `retrieve(query, k, file_filter)` is the main entry point
- Hybrid search via `search_type="hybrid"` on AzureSearch; falls back to vector on error
- Deduplication keyed on `(file_hash, page_content[:100])`

### Modified Files

#### `core/config/settings.py`
New settings added:
```python
self.retrieval_query_rewriting_enabled  # default: false
self.retrieval_hybrid_search_enabled    # default: true
self.retrieval_reranking_enabled        # default: false
self.retrieval_candidate_count          # default: 50
self.retrieval_top_k                    # default: 5
self.cohere_api_key                     # default: None
self.cohere_rerank_model                # default: "rerank-english-v3.0"

@property cohere_enabled -> bool
```

#### `core/orchestrator.py`
- Import: `from .retrieval import AdvancedRetriever, QueryRewriter, CohereReranker, LLMReranker`
- `self.advanced_retriever = self._build_advanced_retriever()` (before graph_repo init)
- New method `_build_advanced_retriever()` in PRIVATE HELPERS section
- Pass `advanced_retriever=self.advanced_retriever` to `QueryService(...)`

#### `core/services/query_service.py` (remaining changes)
- Add `_retrieve(query, k)` helper that uses `advanced_retriever` if set, else falls back
- `ask()` line ~59: `self.vector_store.similarity_search(query, k=3)` → `self._retrieve(query, k=5)`
- `ask_stream()` line ~245: same replacement
- Update QA prompt to Sikich consultant persona with citation guidance

#### `core/agent/tools.py`
- `SearchDocsInput.k`: default=3, le=10 → default=5, le=20
- `search_documents` body: use `orchestrator.advanced_retriever.retrieve()` if available

---

## Part 2: Dynamic Graph Extraction

### How It Works

```
For each document chunk:
  → fast LLM reads chunk text (capped at 1500 chars)
  → returns JSON: {"entities": [...], "relationships": [...]}

Across all chunks:
  → deduplicate entities by ID (same entity in 10 chunks → 1 vertex)
  → upsert all entities as Gremlin vertices (any label)
  → add MENTIONED_IN edge from each entity to the Document vertex
  → upsert inter-entity relationships as Gremlin edges
```

### Entity/Relationship Schema

- **Entity labels**: Person, Organization, Project, Technology, Location, Concept, Product, Date, Value
- **Relationship types**: WORKS_FOR, LOCATED_IN, PART_OF, USES, INVOLVES, RELATED_TO, REQUIRES, BELONGS_TO
- **Entity IDs**: lowercase underscores, label-prefixed (e.g., `person_john_smith`, `org_microsoft`)
- **Linking edge**: `MENTIONED_IN` (entity → Document vertex)

### New File: `core/processing/graph_extractor.py`

`DynamicGraphExtractor.extract_and_upsert(chunks, file_hash)` returns stats dict:
```python
{"entities_upserted": int, "relationships_upserted": int, "chunks_processed": int, "errors": int}
```

### Modified Files

#### `core/services/ingest_service.py`
New method `_extract_dynamic_graph(file_hash, version, metadata_obj)`:
- Gated by `self.graph_repo`
- Retrieves chunks via `_retrieve_chunks_for_file()`
- Stamps `processing_versions["dynamic_graph_extraction"] = version`
- Called in `_process_single_file()` after `_populate_graph()`

#### `core/services/reprocessing_service.py`
New `elif process_name == "dynamic_graph_extraction":` case in `submit_reprocessing_job()`

---

## Verification

```bash
# 1. Install new packages
pip install cohere>=5.0.0

# 2. Test QueryRewriter
python -c "
from core.config.settings import Settings
from core.llm.provider import LLMProvider
from core.retrieval.query_rewriter import QueryRewriter
qr = QueryRewriter(LLMProvider(Settings()).get_llm('fast'))
v = qr.rewrite('What are the SOW payment terms?')
print(v); assert v[0] == 'What are the SOW payment terms?'
"

# 3. Test LLMReranker
python -c "
from langchain_core.documents import Document
from core.retrieval.reranker import LLMReranker
from core.llm.provider import LLMProvider
from core.config.settings import Settings
r = LLMReranker(LLMProvider(Settings()).get_llm('fast'))
docs = [Document(page_content=f'doc about topic {i}') for i in range(8)]
result = r.rerank('payment terms', docs, top_k=3)
assert len(result) == 3; print('LLMReranker OK')
"

# 4. Integration test — AdvancedRetriever
python -c "
from core.orchestrator import EnhancedAzureRAGOrchestrator
o = EnhancedAzureRAGOrchestrator()
docs = o.advanced_retriever.retrieve('payment terms', k=5)
assert len(docs) <= 5; print(f'Retrieved {len(docs)} docs via hybrid search')
"

# 5. End-to-end ask() (unchanged signature)
python -c "
from core.orchestrator import EnhancedAzureRAGOrchestrator
o = EnhancedAzureRAGOrchestrator()
ans, src = o.ask('What are the key deliverables?')
assert isinstance(ans, str); print(ans[:200])
"

# 6. Trigger full backfill of all existing documents (after server is running)
curl -X POST http://localhost:8000/api/reprocess \
  -H 'Content-Type: application/json' \
  -d '{"process_name": "dynamic_graph_extraction", "target_version": "v1"}'
```

---

## Critical Files

| File | Change |
|---|---|
| `core/retrieval/query_rewriter.py` | **NEW** |
| `core/retrieval/reranker.py` | **NEW** |
| `core/retrieval/advanced_retriever.py` | **NEW** |
| `core/retrieval/__init__.py` | **NEW** |
| `core/processing/graph_extractor.py` | **NEW** — DynamicGraphExtractor |
| `core/services/ingest_service.py` | Add `_extract_dynamic_graph()` + pipeline call |
| `core/services/reprocessing_service.py` | Add `"dynamic_graph_extraction"` case |
| `core/orchestrator.py` | Add `_build_advanced_retriever()`, wire to QueryService |
| `core/services/query_service.py` | Add `_retrieve()`, update 2 call sites, update QA prompt |
| `core/agent/tools.py` | Update `search_documents` to use `advanced_retriever` |
| `core/config/settings.py` | Add 7 new settings + `cohere_enabled` property |
| `requirements.txt` | Add `cohere>=5.0.0` |
