# Retrieval & Search Tuning

How to adjust how the Sikich Assistant finds information in your documents. Every setting here maps to a real `RETRIEVAL_*` environment variable defined in `core/config/settings.py`.

---

## Business Value at a Glance

| Setting | Lever it gives you |
|---|---|
| **`RETRIEVAL_HYBRID_SEARCH_ENABLED`** | Combines exact keyword matches (project codes, IDs) with semantic recall — best for libraries that mix structured terms and prose |
| **`RETRIEVAL_QUERY_REWRITING_ENABLED`** | Higher recall on ambiguous questions at modest cost (3 LLM calls per query) — pays off when users ask in their own words |
| **`RETRIEVAL_RERANKING_ENABLED`** | Higher precision; pushes the most relevant chunks to the top — biggest impact in noisy / large libraries |
| **`RETRIEVAL_CANDIDATE_COUNT`** | Trade thoroughness vs. cost — more candidates = better recall but more reranking work |
| **`RETRIEVAL_TOP_K`** | How much context the LLM sees — higher = more complete answers, more tokens, more cost |

Bottom line: these five settings are how you tune the **answer quality / cost / latency** triangle without writing code.

---

## What You Can Actually Tune

There are **exactly 5 retrieval settings**:

| Env Var | Default | On/Off or Number |
|---|---|---|
| `RETRIEVAL_HYBRID_SEARCH_ENABLED` | `true` | Toggle |
| `RETRIEVAL_QUERY_REWRITING_ENABLED` | `true` | Toggle |
| `RETRIEVAL_RERANKING_ENABLED` | `false` | Toggle |
| `RETRIEVAL_CANDIDATE_COUNT` | `50` | Number |
| `RETRIEVAL_TOP_K` | `10` | Number |

All are read at backend startup. Changing them requires a `.env` edit and a backend restart.

---

## How the Retrieval Pipeline Works

```mermaid
flowchart LR
    A["User query"] --> B{"Query rewriting<br/>enabled?"}
    B -->|"Yes"| C["Generate 3<br/>variant queries"]
    B -->|"No"| D["Use original<br/>query only"]
    C --> E{"Hybrid search<br/>enabled?"}
    D --> E
    E -->|"Yes"| F["Vector + BM25<br/>in Azure AI Search"]
    E -->|"No"| G["Vector similarity<br/>only"]
    F --> H["Retrieve<br/>CANDIDATE_COUNT<br/>chunks"]
    G --> H
    H --> I["Deduplicate"]
    I --> J{"Reranking<br/>enabled?"}
    J -->|"Yes (Cohere key set)"| K["Cohere reranks"]
    J -->|"Yes (no Cohere)"| L["LLM reranks"]
    J -->|"No"| M["Skip reranking"]
    K --> N["Return<br/>TOP_K chunks"]
    L --> N
    M --> N
```

---

## Setting 1: Hybrid Search

**`RETRIEVAL_HYBRID_SEARCH_ENABLED`** — default `true`

### What it does
Azure AI Search combines two scoring approaches:
- **Vector similarity**: finds chunks with similar meaning (even if different words)
- **BM25 keyword**: finds chunks with matching words (classic full-text search)

When `true`, Azure combines both. When `false`, only vector similarity is used.

### When to leave it on (recommended)
- Most business queries benefit from keyword + semantic matching
- Handles both "find the SOW with rate $250/hr" (keyword) and "find documents about cost optimization" (semantic)

### When to turn it off
- If keyword matching is polluting results (e.g., common words like "project" match too much)
- Rarely needed — test before changing

### How to change
```env
RETRIEVAL_HYBRID_SEARCH_ENABLED=true   # or false
```
Restart backend.

---

## Setting 2: Query Rewriting

**`RETRIEVAL_QUERY_REWRITING_ENABLED`** — default `true`

### What it does
When a query comes in, the system asks the fast LLM to generate **3 variant phrasings** of the question, then searches each and merges results. This broadens recall when users phrase questions unexpectedly.

Example:
> Original: "What's our rate for Litify implementations?"
> Variant 1: "Billing rate Litify consulting"
> Variant 2: "Hourly cost for Litify project work"
> Variant 3: "Fees for Litify engagement services"

The prompt that drives this is in `core/retrieval/query_rewriter.py`.

### Cost impact
- Each query: **+1 fast LLM call** (generates all variants at once) **+ 3 search calls** instead of 1
- Usually adds ~200–500ms per query
- Search calls are cheap; LLM call uses the fast model (`AZURE_OPENAI_CHAT_DEPLOYMENT_FAST`)

### When to turn it off
- Users are phrasing queries precisely (e.g., technical users)
- Latency matters more than recall
- Cost optimization for high-volume internal use

### How to change
```env
RETRIEVAL_QUERY_REWRITING_ENABLED=true   # or false
```
Restart backend.

**Note**: The number of variants (3) is hardcoded at `n_variants = 3` in `query_rewriter.py` and cannot be tuned via env.

---

## Setting 3: Reranking

**`RETRIEVAL_RERANKING_ENABLED`** — default `false`

### What it does
After retrieving the candidate pool, a reranker re-scores each chunk for relevance against the original query. The top-ranked chunks are then passed to the agent.

### Two reranker implementations (automatic)
The system picks one based on whether Cohere is configured:

| Condition | Reranker used | Speed | Quality |
|---|---|---|---|
| `COHERE_API_KEY` is set | **Cohere** (`rerank-english-v3.0` by default) | Fast | High (purpose-built) |
| `COHERE_API_KEY` not set | **LLM reranker** (uses `AZURE_OPENAI_CHAT_DEPLOYMENT_FAST`) | Slower | Moderate |

See `core/retrieval/reranker.py` for the LLM reranker prompt.

### When to turn it on
- When users report irrelevant chunks appearing at the top of sources
- When you've already set up Cohere (cheap, high quality)
- When answer quality matters more than ~1s extra latency

### When to leave it off (default)
- Default Azure AI Search ranking is usually good enough
- Reranking adds latency and cost (Cohere API or LLM tokens)

### How to change
```env
RETRIEVAL_RERANKING_ENABLED=true
COHERE_API_KEY=your-cohere-key          # recommended when reranking is on
COHERE_RERANK_MODEL=rerank-english-v3.0 # default is fine
```
Restart backend.

---

## Setting 4: Candidate Count

**`RETRIEVAL_CANDIDATE_COUNT`** — default `50`

### What it does
The initial search retrieves this many chunks as candidates, **before** reranking narrows them down to `RETRIEVAL_TOP_K`.

### When it matters
- **Only matters when reranking is on.** When reranking is off, the system uses `RETRIEVAL_TOP_K` directly.
- Larger pool → reranker has more to choose from → potentially better top-k → but slower

### Tuning guidance
| Value | When to use |
|---|---|
| `25` | Fast reranking, moderate quality. Good for quick Q&A. |
| `50` (default) | Balanced. Works well for most cases. |
| `100` | Best quality when using Cohere (it scales well). Noticeably slower with LLM reranker. |

### How to change
```env
RETRIEVAL_CANDIDATE_COUNT=50
```
Restart backend.

---

## Setting 5: Top-K

**`RETRIEVAL_TOP_K`** — default `10`

### What it does
The final number of chunks passed to the agent as context for answering. This is what the user's "sources" count is based on.

### Tuning guidance
| Value | Effect |
|---|---|
| `3–5` | Fast, focused. Agent gets clearest top results. Can miss context. |
| `10` (default) | Balanced. Enough context for thorough answers without overload. |
| `15–20` | Broader context. Useful for "list all" / coverage queries. Slower and costlier. |

### Interaction with the agent
The agent also has tools that override top-K for specific queries:
- `search_documents(query, exhaustive=True)` → always returns up to 20 (hardcoded in the tool, not this setting)
- `search_documents(query, k=...)` → explicit k argument from the agent

So raising `RETRIEVAL_TOP_K` affects the default for agent calls that don't specify `k`.

### How to change
```env
RETRIEVAL_TOP_K=10
```
Restart backend.

---

## Recommended Configurations

### Fast Mode (lowest latency, lowest cost)
```env
RETRIEVAL_HYBRID_SEARCH_ENABLED=true
RETRIEVAL_QUERY_REWRITING_ENABLED=false
RETRIEVAL_RERANKING_ENABLED=false
RETRIEVAL_CANDIDATE_COUNT=50
RETRIEVAL_TOP_K=5
```
Result: ~300–500ms retrieval, one search call per query.

### Balanced Mode (default, shipped setting)
```env
RETRIEVAL_HYBRID_SEARCH_ENABLED=true
RETRIEVAL_QUERY_REWRITING_ENABLED=true
RETRIEVAL_RERANKING_ENABLED=false
RETRIEVAL_CANDIDATE_COUNT=50
RETRIEVAL_TOP_K=10
```
Result: ~700ms–1.2s retrieval, 1 LLM call + 3 search calls per query.

### Quality Mode (best answers, higher cost)
```env
RETRIEVAL_HYBRID_SEARCH_ENABLED=true
RETRIEVAL_QUERY_REWRITING_ENABLED=true
RETRIEVAL_RERANKING_ENABLED=true
RETRIEVAL_CANDIDATE_COUNT=100
RETRIEVAL_TOP_K=15
COHERE_API_KEY=...
```
Result: ~1–2s retrieval, multiple LLM calls, Cohere cost per query.

---

## Diagnosing Retrieval Problems

### Symptom: "Agent says it can't find information that's clearly in a document"
Likely causes and fixes, in order:

1. **Query rewriting may be hurting**: Turn it off and test the exact same query.
   ```env
   RETRIEVAL_QUERY_REWRITING_ENABLED=false
   ```
2. **Hybrid search may be filtering out the chunk**: Test with vector-only.
   ```env
   RETRIEVAL_HYBRID_SEARCH_ENABLED=false
   ```
3. **Top-K too low**: Raise it.
   ```env
   RETRIEVAL_TOP_K=20
   ```
4. **Document may not be chunked well** — check if the document was ingested with the v2 smart chunker (see reprocessing docs).

### Symptom: "Too many irrelevant results in sources panel"
1. Enable reranking (with Cohere for best results):
   ```env
   RETRIEVAL_RERANKING_ENABLED=true
   COHERE_API_KEY=...
   ```
2. Lower top-K: `RETRIEVAL_TOP_K=5`

### Symptom: "Retrieval is too slow"
1. Disable query rewriting (saves ~300–500ms):
   ```env
   RETRIEVAL_QUERY_REWRITING_ENABLED=false
   ```
2. Disable reranking if on
3. Lower candidate count if reranking is on: `RETRIEVAL_CANDIDATE_COUNT=25`

---

## What You Cannot Tune

These do NOT exist as settings — they were fabricated in earlier drafts:

- ❌ Semantic vs. keyword weight sliders (Azure handles internally)
- ❌ A `search_config.json` file
- ❌ Keyword boost tables
- ❌ Custom query expansion dictionaries
- ❌ Ranking weight dials (relevance vs. freshness vs. popularity)
- ❌ Per-field metadata weights
- ❌ Search result caching / TTL

If you need any of these, it requires new code, not a settings change.
