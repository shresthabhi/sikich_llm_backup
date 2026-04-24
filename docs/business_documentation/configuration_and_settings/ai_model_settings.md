# AI Model Settings

How the Sikich Assistant chooses, configures, and uses Azure OpenAI models — and the few knobs you have to control AI behavior cost, speed, and quality.

> **Where these live**: All AI model settings are environment variables in `.env`. Models themselves are Azure OpenAI *deployments* (you provision them in the Azure portal); the assistant only references them by name.

---

## The Three Models the Assistant Uses

Internally, the assistant maintains three separate model clients (`core/llm/provider.py`):

| Internal name | Default deployment | Used for | Why this model |
|---|---|---|---|
| **Smart LLM** | `gpt-4` | Agent reasoning, tool selection, complex Q&A, summaries, entity extraction, document generation | Highest reasoning quality; chosen wherever a wrong answer has business cost |
| **Fast LLM** | `gpt-35-turbo` | Lightweight tasks: query rewriting, LLM-based reranking, internal classifications | 10–20× cheaper and 2–4× faster — used wherever "good enough" is good enough |
| **Embedding model** | *required, no default* | Converting text into vectors for semantic search (every chunk + every query) | Powers the entire search experience; quality of search ≈ quality of embeddings |

### Business Value of Splitting Smart vs. Fast

Running every operation through the smart model would roughly **5–10× the monthly Azure bill** with little quality gain on simple tasks. The split:

- **Cost control** — query variants and rerank passes (which run on every chat turn) use the cheap model
- **Latency control** — fast model returns query rewrites in <1 second instead of 3–5
- **Quality where it matters** — every user-facing answer and every generated document goes through the smart model

---

## Where the Settings Live

```
.env (root)
└─ AZURE_OPENAI_*           ← endpoint, key, deployment names
└─ LLM_TEMPERATURE          ← randomness control
└─ MAX_TOOL_CALLS           ← agent reasoning ceiling
```

All of these are read once at backend startup (`core/config/settings.py`). **Changes require a restart** — there is no hot-reload.

---

## Settings Reference

### 1. Azure OpenAI Connection (Required)

| Variable | Default | What It Controls |
|---|---|---|
| `AZURE_OPENAI_ENDPOINT` | *required* | Azure OpenAI service URL (region-specific) |
| `AZURE_OPENAI_API_KEY` | *required* | Authentication key |

**Business value**: Lets you swap regions, key-rotate, or move between Azure subscriptions without code changes — important for compliance audits and disaster recovery.

### 2. Model Deployment Names

These are the names you assigned in the Azure OpenAI portal when you deployed each model.

| Variable | Default | What It Controls |
|---|---|---|
| `AZURE_OPENAI_CHAT_DEPLOYMENT_SMART` | `"gpt-4"` | Deployment used for the Smart LLM |
| `AZURE_OPENAI_CHAT_DEPLOYMENT_FAST` | `"gpt-35-turbo"` | Deployment used for the Fast LLM |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | *required* | Deployment for the embedding model (typically `text-embedding-3-large`) |

**Business value**: You can upgrade models (e.g., move smart from `gpt-4` to `gpt-4o` to `gpt-4-turbo`) without touching code — just redeploy in Azure and update the `.env` value. Useful when:
- A new model is released that's cheaper or higher-quality
- You want A/B test two models against each other
- Capacity quotas force you to use a different deployment temporarily

> **Note**: `azure_openai_api_version` is hardcoded to `"2024-02-01"` (`settings.py:25`) and cannot be changed via env. Update it in the Python source if Azure mandates a new version.

### 3. LLM Behavior Knobs

| Variable | Default | What It Controls |
|---|---|---|
| `LLM_TEMPERATURE` | `0` | Randomness of model outputs. `0` = deterministic. Up to `2` = more creative/varied. |
| `MAX_TOOL_CALLS` | `5` | Maximum number of tool invocations the agent is allowed per question. |

#### `LLM_TEMPERATURE` — Choosing the Right Setting

| Value | Behavior | When to use |
|---|---|---|
| `0` (default) | Same question → same answer every time | **Production default** — maximum predictability, easier to audit, easier to support users |
| `0.3 – 0.5` | Slight variation in phrasing, same facts | When responses feel too robotic but you still need factual consistency |
| `0.7 – 1.0` | Noticeable creativity in wording and structure | Brainstorming sessions, drafting marketing copy from documents |
| `> 1.0` | Highly varied; risk of hallucination | Almost never recommended for an enterprise RAG system |

**Business value of `temperature=0`**: Predictability. When two consultants ask the same question on different days, they get the same answer — which makes the assistant trustworthy as a reference, defendable in client conversations, and reproducible for audit.

#### `MAX_TOOL_CALLS` — Agent Reasoning Budget

The agent uses tools (search, summarization, graph queries, etc.) to answer questions. Each tool call is a round-trip to the smart LLM. This setting caps how many round-trips the agent can take per user question.

| Value | Trade-off |
|---|---|
| `3` | Faster answers, lower cost, may give up on complex multi-step questions |
| `5` (default) | Balanced — handles most "compare X and Y" or "find all docs for client Z" |
| `8 – 10` | Thorough — better at exhaustive coverage queries, but cost per query roughly doubles |
| `> 10` | Rarely worth it — agent loops produce diminishing returns |

**Business value**: This is your primary lever for controlling **per-query cost**. A typical chat session in agent mode might cost $0.05 with `MAX_TOOL_CALLS=5` and $0.10 with `MAX_TOOL_CALLS=10`. Multiplied by thousands of queries per month, the difference is real.

When the limit is reached, the agent gracefully returns a message like *"I've reached the maximum number of tool calls for this query. Here's what I found so far..."* rather than crashing — see [AI Question Answering](../processes/ai_question_answering.md).

---

## How the Models Are Used Across the System

```mermaid
flowchart TD
    A["User uploads document"] --> B["Embedding model<br/>(chunk → vector)"]
    A --> C["Smart LLM<br/>(short + long summary,<br/>entity extraction)"]

    D["User asks a question"] --> E["Embedding model<br/>(query → vector)"]
    E --> F{"Query rewriting<br/>enabled?"}
    F -->|"Yes"| G["Fast LLM<br/>(generate 3 variants)"]
    F -->|"No"| H["Search index"]
    G --> H
    H --> I{"Reranking<br/>enabled?"}
    I -->|"Yes, Cohere"| J["Cohere API"]
    I -->|"Yes, LLM"| K["Fast LLM<br/>(rerank candidates)"]
    I -->|"No"| L["Smart LLM<br/>(answer + cite)"]
    J --> L
    K --> L

    M["User generates document"] --> N["Smart LLM<br/>(extract variables<br/>from reference)"]
    N --> O["Smart LLM<br/>(fill template)"]

    style C fill:#ffcdd2
    style L fill:#ffcdd2
    style N fill:#ffcdd2
    style O fill:#ffcdd2
    style G fill:#fff9c4
    style K fill:#fff9c4
    style B fill:#bbdefb
    style E fill:#bbdefb
```

**Color key**: 🔴 Smart LLM | 🟡 Fast LLM | 🔵 Embedding model

---

## Common Tuning Scenarios

### Scenario 1 — "Answers feel too robotic"

```env
LLM_TEMPERATURE=0.3
```

**Business impact**: Slight personality in responses; minimal risk of factual drift. Restart required.

### Scenario 2 — "Costs are too high"

```env
MAX_TOOL_CALLS=3
AZURE_OPENAI_CHAT_DEPLOYMENT_SMART=gpt-4o-mini   # if available in your Azure
```

**Business impact**: Cuts per-query cost roughly in half. Some complex queries will be answered with less depth.

### Scenario 3 — "Want better answers for hard multi-document questions"

```env
MAX_TOOL_CALLS=8
RETRIEVAL_RERANKING_ENABLED=true
```

**Business impact**: 30–60% higher cost per query, noticeably better coverage on "compare", "find all", and "summarize across" questions.

### Scenario 4 — "Want to test a new model before committing"

```env
# Old:
# AZURE_OPENAI_CHAT_DEPLOYMENT_SMART=gpt-4

# New:
AZURE_OPENAI_CHAT_DEPLOYMENT_SMART=gpt-4o
```

**Business impact**: Zero risk to existing data — the model only affects new requests. Roll back instantly by reverting the env var.

---

## What's NOT Configurable

These would require code edits in `core/llm/provider.py`:

- ❌ **Streaming on/off** — smart LLM is hardcoded to `streaming=True` (so chat responses appear word-by-word). Fast LLM is non-streaming.
- ❌ **Per-tool model assignment** — you can't tell *one specific tool* to use the fast model. The smart/fast split is global.
- ❌ **Model fallback logic** — if the smart model is rate-limited, there's no automatic fallback to the fast model.
- ❌ **Token limits / max output length** — controlled by Azure model defaults.

---

## Business Value Summary

| Setting | Lever it gives you |
|---|---|
| Smart vs. fast deployments | Quality where it matters, cost savings where it doesn't |
| `LLM_TEMPERATURE` | Predictability and audit-friendliness vs. response variety |
| `MAX_TOOL_CALLS` | Per-query cost ceiling and response latency |
| Deployment names | Zero-code-change model upgrades and A/B testing |
| Embedding deployment | Foundation of search quality — change cautiously, requires reindexing all documents |

---

## Related

- [Environment Variables Reference](environment_variables.md) — every `.env` variable in one table
- [Retrieval & Search Tuning](retrieval_tuning.md) — how search uses these models
- [Agent Prompt Customization](prompt_customization.md) — what the smart LLM is told to do
- [Optional Services](optional_services.md) — Cohere, Document Intelligence
- [Enrichment Limits](enrichment_limits.md) — how much text the smart LLM sees per enrichment call
