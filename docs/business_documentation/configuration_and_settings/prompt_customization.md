# Agent Prompt Customization

How to change what the AI agent says and how it behaves. Every prompt documented here exists in the actual codebase — file paths and line numbers are included.

> **Important**: Prompts are **Python strings in source files**, not config files. Editing them requires editing Python and restarting the backend.

---

## Business Value at a Glance

| Prompt section | Business value of customizing it |
|---|---|
| **`PROMPT_BASE`** (identity, formatting, planning rules) | Sets the assistant's voice and discipline — consistent persona across every conversation |
| **`PROMPT_SEARCH`** (coverage rules, retry logic) | Tunes how exhaustive the agent is on "list all" / "find every" queries — trade thoroughness vs. speed |
| **`PROMPT_GENERATE`** (9-step doc generation workflow) | Defines the firm's "how we make a SOW" methodology — institutional knowledge in prompt form |
| **`PROMPT_GRAPH`** (when/how to use the knowledge graph) | Controls when the agent reaches into cross-document relationships vs. flat search |
| **`ANONYMIZED_MODE_RULES`** | The behavioral guarantee that anonymized chat never leaks identifying details — compliance-critical |
| **`_TOOL_DESCRIPTIONS`** | Each tool's one-line pitch to the agent — clearer descriptions = better tool selection = fewer wrong-tool detours |

Bottom line: prompts are where you encode firm policy, voice, and methodology *without* paying for model fine-tuning.

---

## Where Prompts Live

All agent-facing prompts are in two locations:

### Main agent prompts
**File**: `core/agent/prompts.py`

| Constant | Lines | Purpose |
|---|---|---|
| `PROMPT_BASE` | 61–149 | Core assistant identity, conversation rules, planning, formatting |
| `PROMPT_SEARCH` | 156–213 | Search strategy — coverage queries, "list all" rules, retry logic |
| `PROMPT_COMPARE` | 216–230 | How to approach multi-document comparisons |
| `PROMPT_SUMMARY` | 233–248 | When to use precomputed vs. fresh summaries |
| `PROMPT_GENERATE` | 251–310 | Document generation workflow (SOW-style docs) |
| `PROMPT_GRAPH` | 313–346 | When and how to use the knowledge graph |
| `PROMPT_COLLECTION` | 349–353 | Collection-level analysis patterns |
| `_TOOL_DESCRIPTIONS` | 10–54 | One-line description of each of the 14 agent tools |
| `ANONYMIZED_MODE_RULES` | 440–485 | How the agent behaves in anonymized mode |
| `AGENT_SYSTEM_PROMPT_CONCISE` | 489–527 | Shorter alternative prompt (not active by default) |

### Specialized (non-agent) prompts
These control pipeline steps, not the agent:

| File | Purpose |
|---|---|
| `core/retrieval/query_rewriter.py` | Prompt that generates 3 query variants |
| `core/retrieval/reranker.py` | Prompt that scores candidate chunks for relevance |
| `core/processing/graph_extractor.py` | Prompt that extracts entities and relationships for the knowledge graph |
| `core/document_generation/template_analyzer.py` | Prompt that analyzes a DOCX to find variable placeholders |
| `core/document_generation/variable_collector.py` | Prompt that extracts variable values from a reference document |

---

## How the Agent Prompt Is Assembled

At runtime, the agent prompt is **dynamically built** based on the query type. This is different from a single static prompt.

```mermaid
flowchart TD
    A["User query arrives"] --> B["query_classifier.py<br/>detects query category"]
    B --> C["build_prompt(categories, tool_names)"]
    C --> D["PROMPT_BASE<br/>(always included)"]
    D --> E{"Category matches?"}
    E -->|"search"| F["Append PROMPT_SEARCH"]
    E -->|"compare"| G["Append PROMPT_COMPARE"]
    E -->|"summary"| H["Append PROMPT_SUMMARY"]
    E -->|"generate"| I["Append PROMPT_GENERATE"]
    E -->|"graph"| J["Append PROMPT_GRAPH"]
    E -->|"collection"| K["Append PROMPT_COLLECTION"]
    F --> L["Final prompt sent to LLM"]
    G --> L
    H --> L
    I --> L
    J --> L
    K --> L
```

The logic lives in `build_prompt()` at `prompts.py:374–407`.

The default full prompt (all sections) is pre-built as `AGENT_SYSTEM_PROMPT` at line 433.

---

## How to Edit a Prompt (Step-by-Step)

### 1. Identify which section to edit

Match the behavior you want to change with the table above. Some examples:

| I want to change... | Edit this section |
|---|---|
| Agent's tone and base persona | `PROMPT_BASE` |
| How agent searches for "list all" queries | `PROMPT_SEARCH` |
| Document generation workflow steps | `PROMPT_GENERATE` |
| When agent uses knowledge graph vs. search | `PROMPT_GRAPH` |
| What agent says in anonymized mode | `ANONYMIZED_MODE_RULES` |
| What a tool does (agent's understanding) | `_TOOL_DESCRIPTIONS` dict |

### 2. Open the file and edit the string

Example: editing `PROMPT_BASE` to make the tone more formal.

```python
# core/agent/prompts.py, line 61

PROMPT_BASE = """You are a document research assistant for consulting teams.
...
```

Change to:

```python
PROMPT_BASE = """You are a senior research advisor for a professional
services firm. Maintain a formal, precise tone at all times.
...
```

### 3. Save and restart the backend

```bash
# Kill running uvicorn, then:
uvicorn api.main:app --reload
```

The `--reload` flag picks up Python file changes, but agent state held in `core/orchestrator.py` may still need a full restart.

### 4. Test

Ask a question that exercises the changed section. Compare against the behavior before.

### 5. Commit (or revert)

If the behavior is correct, commit the change. If it's worse, revert with `git checkout core/agent/prompts.py`.

---

## Section-by-Section Reference

### `PROMPT_BASE` (core behavior)

What's defined here:
- Agent identity: "document research assistant for consulting teams"
- Conversation context rules (maintaining context across turns)
- Agentic planning rules ("state a brief plan...")
- Multi-question structuring (use `##` headers)
- Knowledge source policy (documents first, never blend silently)
- Formatting guidelines (headers, bullets, citations)
- Response guidelines (precision, citation, extract-don't-link)

**Common edits**:
- Change tone ("formal advisor" vs. "helpful assistant")
- Change citation style (e.g., include page numbers always)
- Add or remove the "Plan:" requirement
- Change how the agent handles "not found" cases

---

### `PROMPT_SEARCH` (search strategy)

What's defined here:
- Coverage query rules: search 2–3 times with different angles, use `exhaustive=True`
- "Always search broad first" — no `doc_category` filter on first search
- Retry logic: broaden query on failure, try at least 2–3 variations
- Ranking/comparison query handling (top N, highest X)
- Rules for when to use `doc_category` filter

**Common edits**:
- Change the minimum number of retry searches (currently 2–3)
- Adjust when `exhaustive=True` is required
- Add rules for domain-specific search patterns (e.g., always search by client name first)

---

### `PROMPT_GENERATE` (document generation workflow)

What's defined here:
- The 9-step document generation workflow (search → extract structure → extract vars → generate)
- "Like X" / "similar to X" detection rules
- Conversational requirement gathering
- Rules for financial terms extraction with `focus_area`

**Common edits**:
- Add new template types (e.g., proposals, MSAs) with specific workflows
- Change which fields are always required vs. optional
- Adjust how the agent presents extracted variables to the user
- Add custom business rules (e.g., "always validate effective_date is not in the past")

---

### `PROMPT_GRAPH` (knowledge graph usage)

What's defined here:
- When to use `run_graph_query` vs. `search_documents`
- Common Gremlin query patterns (list clients, documents for client, technologies)
- Graph + vector combination patterns
- When to prefer `get_client_overview` / `find_similar_projects` over raw Gremlin

**Only relevant if** `graph_enabled` is true (requires `COSMOS_GREMLIN_ENDPOINT` and `COSMOS_GREMLIN_KEY` in `.env`).

**Common edits**:
- Add new Gremlin query examples for your specific graph structure
- Adjust when the agent should try graph first vs. vector first
- Document new edge or vertex types if you've extended the graph schema

---

### `_TOOL_DESCRIPTIONS` (tool capabilities section)

What's defined here:
- A dictionary mapping tool function name to a one-line description

```python
_TOOL_DESCRIPTIONS = {
    "search_documents": "Search for specific information across all documents...",
    "list_files": "View all available documents and filter by tags",
    ...
}
```

These are substituted into the "Your Capabilities" section of `PROMPT_BASE` at prompt build time.

**Common edits**:
- Refine descriptions when the agent is misusing a tool
- Add a description for a new tool you've added to `ALL_TOOLS` in `core/agent/tools.py`
- Tighten language to discourage over-use of slow tools (e.g., `summarize_document`)

---

### `ANONYMIZED_MODE_RULES` (anonymized-mode behavior)

What's defined here:
- How the agent speaks when `anonymized_only=true` is passed in the query
- "Speak as Sikich sharing expertise" framing
- Rules about never naming clients, never mentioning placeholder IDs
- How to handle "what client" questions

**Appended to the prompt** when anonymized mode is active (controlled at query time, not via env).

**Common edits**:
- Change the framing (e.g., "Sikich" → "our firm")
- Adjust what the agent says when asked about a specific client
- Add rules for domain-specific redaction (e.g., never mention dollar amounts)

---

### `AGENT_SYSTEM_PROMPT_CONCISE` (shorter alternative)

**Not active by default.** A shorter prompt intended for cost-sensitive scenarios. To use it, you'd need to edit `core/agent/agent_executor.py` to reference this constant instead of `AGENT_SYSTEM_PROMPT`.

**Common reason to edit**: if you want to build a "light mode" agent for simple internal use and reduce token costs.

---

## Editing Specialized Prompts

### Query rewriter prompt
**File**: `core/retrieval/query_rewriter.py`

Controls what the 3 query variants look like. Currently asks the LLM to produce semantically similar rephrasings.

**Common edit**: adjust to produce more aggressive variations (e.g., include synonyms) or more conservative ones (e.g., stay closer to the original wording).

Note: the count `n_variants = 3` is hardcoded. Changing it requires a code edit.

### Reranker prompt
**File**: `core/retrieval/reranker.py`

Controls how the LLM reranker (used when Cohere isn't configured) scores chunks against a query. Returns JSON array of top-k indices.

**Common edit**: adjust the scoring criteria (e.g., weight more toward recency, prefer chunks with structured content).

### Graph extraction prompt
**File**: `core/processing/graph_extractor.py`

Controls what entity types and relationship types are extracted from chunks and written to the knowledge graph.

**Common edits**:
- Add new entity types (e.g., `Regulation`, `Framework`)
- Add new relationship types
- Tune how aggressively the LLM should extract (more entities vs. stricter matches)

Affects all future uploads and reprocessing. Existing graph data is not auto-updated.

### Template variable extraction prompts
**Files**: `core/document_generation/template_analyzer.py` and `variable_collector.py`

- `template_analyzer.py` analyzes a DOCX to find placeholder variables
- `variable_collector.py` extracts variable values from a reference document

**Common edits**:
- Refine what counts as a "required" vs. "optional" variable
- Adjust how dates, currency, and arrays are formatted
- Tune the extraction prompt for domain-specific variables (e.g., always extract billing rates as decimals)

---

## Testing Prompt Changes

There's no automated prompt test suite. The workflow is manual:

```mermaid
flowchart LR
    A["Save prompt change"] --> B["Restart backend"]
    B --> C["Pick 3–5 test queries<br/>that exercise the change"]
    C --> D["Run each, capture output"]
    D --> E["Compare: tone, format,<br/>tool usage, accuracy"]
    E --> F{"Better?"}
    F -->|"Yes"| G["Commit"]
    F -->|"No"| H["Revert and iterate"]
```

**Tip**: Before editing, run your test queries and save the outputs. This gives you a baseline to compare against.

---

## Common Mistakes

| Mistake | Symptom | Fix |
|---|---|---|
| **Broke Python string syntax** | Backend won't start | Check triple quotes and escape sequences |
| **Prompt contradicts another section** | Agent behaves inconsistently | Search all prompts for conflicting instructions |
| **Made prompt too long** | Higher latency and cost per query | Keep additions focused; split into new category if large |
| **Changed tool description so agent stops calling it** | Features silently stop working | Test every tool after editing `_TOOL_DESCRIPTIONS` |
| **Forgot to restart** | No change in behavior | Restart backend (Python reads the file once at import) |
| **Edited while agent is mid-query** | Partial behavior change | Stop backend, edit, restart |

---

## What Is NOT Tunable Via Prompts

The following are **code**, not prompts, and can't be changed by editing prompt strings:

- Which tools are available (defined in `core/agent/tools.py:ALL_TOOLS`)
- Max tool calls per query (set by `MAX_TOOL_CALLS` env var)
- LLM temperature (set by `LLM_TEMPERATURE` env var)
- Which LLM is used for the agent (set by `AZURE_OPENAI_CHAT_DEPLOYMENT_SMART`)
- Agent state machine loop (in `core/agent/agent_executor.py`)
- Query classification logic (in `core/agent/query_classifier.py`)

---

## Rollback

Because prompts are tracked in git, revert with:

```bash
git diff core/agent/prompts.py        # see what changed
git checkout core/agent/prompts.py    # revert to last committed version
```

Then restart the backend.
