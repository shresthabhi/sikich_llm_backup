# AI Tools Reference

## TL;DR
The AI Agent Mode in Sikich Assistant has access to **14 specialized tools** registered in `core/agent/tools.py`. The agent picks which tool(s) to call based on the user's question, runs them (up to 5 calls per question), and uses the results to compose its answer. Tools fall into four groups: **search & file lookup**, **content analysis**, **document generation**, and **knowledge graph**.

## Why This Matters
The agent's value comes from being able to do more than answer from a single retrieval. It can list what's in the collection, pull cached summaries instantly, run a side-by-side comparison, extract structured contract variables from a reference SOW, generate a brand-new document from a template, or traverse the knowledge graph to find every project for a given client. Each tool is a small, focused capability — combining them is what produces the assistant's ability to handle multi-step, document-aware requests.

## What Can Go Wrong
- **Wrong tool selection**: The agent might pick `search_documents` when the user wanted `list_files`, or vice versa, leading to mis-scoped answers. The system prompt in `core/agent/prompts.py` contains explicit guidance about when to use which tool to mitigate this.
- **Tool-call cap reached**: The agent is limited to 5 tool calls per question (`MAX_TOOL_CALLS = 5`). For very broad multi-part questions it may have to truncate exploration.
- **Graph tools unavailable**: If `COSMOS_GREMLIN_ENDPOINT` / `COSMOS_GREMLIN_KEY` are not configured, the four graph-based tools return an "unavailable" error.
- **No structure metadata**: `extract_document_structure` returns `has_structure=False` for documents indexed before the SmartChunker upgrade. Reprocessing with `process_name="chunking", target_version="v2_smart_headers"` fixes this.
- **Anonymized mode restrictions**: When the user toggles anonymized mode, tools that touch original (non-anonymized) files return an explicit "not anonymized" error rather than leaking content.

---

## All 14 AI Tools Explained

The list below is the actual `ALL_TOOLS` array in `core/agent/tools.py`. The order is the order the agent sees them.

### Category 1: Search & File Lookup

#### 1. `search_documents`
- **What it does**: Runs a hybrid (semantic + keyword) search across all indexed document chunks. Returns the most relevant chunks with their filename, page number, content, and a view URL.
- **Key parameters**:
  - `query` *(required)* — the search query
  - `k` — how many chunks to return (default 10)
  - `exhaustive=True` — overrides `k` to **40** for "list all" / "what have we done" coverage queries
  - `doc_category` — restrict the search to one document type (e.g. `"SOW"`, `"MSA"`, `"Meeting Notes"`)
  - `file_filter` — substring match on filename
- **When the agent uses it**: The default tool for any factual question that needs document content.
- **Example user question**: *"What are the deliverables in our latest engagement with Acme Law?"*

#### 2. `list_files`
- **What it does**: Lists every document in the collection with filename, file type, size, tags, upload date, and file hash. Optionally filters by tag.
- **Key parameters**: `tags` — list of tag strings to filter on (acts as AND across tags).
- **When the agent uses it**: When the user asks "what documents do we have?" or wants an inventory before drilling deeper.
- **Example user question**: *"Show me everything tagged 'Q1-2025'."*

#### 3. `get_file_info`
- **What it does**: Returns full metadata for one specific file: size, upload date, tags, chunk count, blob name, status, client name, both summaries, and the full extracted-entities JSON.
- **Key parameters**: `filename` *or* `file_hash` (one is required).
- **When the agent uses it**: When a question is scoped to a single named document and needs metadata, not content.
- **Example user question**: *"When was 'Acme MSA v3.docx' uploaded and what's its client?"*

### Category 2: Content Analysis

#### 4. `compare_documents`
- **What it does**: Searches each named document for content relevant to a query, then returns a side-by-side block of the matching chunks per file. Designed for 2–5 documents.
- **Key parameters**: `query` (what to compare), `file_names` (list of filenames).
- **When the agent uses it**: For "compare X vs Y" or "what's different between these" questions.
- **Example user question**: *"Compare the payment terms in 'Acme SOW Phase 1' and 'Acme SOW Phase 2'."*

#### 5. `summarize_document`
- **What it does**: Generates a **fresh** LLM summary of a specific document by retrieving up to 20 of its chunks and prompting the smart model. Slower than the cached variant.
- **Key parameters**: `filename`, `summary_type` — one of `"brief"` (2–3 sentences), `"detailed"` (full paragraph), `"bullets"` (structured key points).
- **When the agent uses it**: When the user asks for a summary in a specific style, or when the cached summary is missing or stale.
- **Example user question**: *"Summarize 'Acme Project Plan.pdf' in bullet form."*

#### 6. `get_precomputed_summary`
- **What it does**: Reads the **cached** `short_summary` and `long_summary` (and the structured `extracted_entities` JSON) from `FileMetadata`. No LLM call, no chunk retrieval — instant.
- **Key parameters**: `filename` *or* `file_hash`.
- **When the agent uses it**: For "what is this document about?" — the fast path, used in preference to `summarize_document` whenever a cached summary already exists.
- **Example user question**: *"What's 'Q1 Risk Register.docx' about?"*

#### 7. `extract_sow_variables`
- **What it does**: Pulls structured business variables out of an existing reference document so a new one can be generated "like it." Different `focus_area` values use different prompts and different retrieval queries.
- **Key parameters**:
  - `filename` *(required)*
  - `focus_area` — one of `"billing and scope"` (default — services, hours, rates, scope items, out-of-scope, client responsibilities), `"project summary"` (project name, client, objectives, timeline, milestones, stakeholders), `"financial terms"` (total value, payment schedule, billing rate, currency, invoicing), or any other free-form string
- **When the agent uses it**: When the user says "create a new SOW like the Acme one" — the agent extracts the source variables, then asks the user only what should change.
- **Example user question**: *"Generate a new SOW similar to 'Acme Phase 1 SOW' but for Beta Corp."*

#### 8. `extract_document_structure`
- **What it does**: Returns the H1/H2/H3 outline of a document by reading header metadata that `SmartChunker` writes onto every chunk. **No LLM call, no blob download.** Returns a list of sections plus a formatted markdown outline string.
- **Key parameters**: `filename` *(required)*, `include_content_preview` (optional — adds a 150-char preview to each section).
- **When the agent uses it**: Right before `extract_sow_variables` when a user asks for a doc "like X" — knowing the structure helps the agent pick which sections to extract from. Also used directly when a user asks "what sections does this document have?".
- **Returns**: `has_structure=False` for documents indexed before SmartChunker (the doc needs reprocessing to populate header metadata).
- **Example user question**: *"What sections are in 'Acme MSA.docx'?"*

### Category 3: Document Generation

#### 9. `list_templates`
- **What it does**: Lists the available DOCX templates from `templates/docx/` with their schemas (`templates/schemas/*.json`).
- **Key parameters**: none.
- **When the agent uses it**: As the first step in any document-generation flow, so the agent knows what templates exist and what variables each one needs.
- **Example user question**: *"What kinds of documents can you generate?"*

#### 10. `generate_document`
- **What it does**: Takes a template ID and a dictionary of variables, fills the template, uploads the result to blob storage, and returns a download URL. Validates required variables before generating.
- **Key parameters**: `template_id`, `variables` (dict matching the template's schema), `output_format` (default `"docx"`).
- **When the agent uses it**: As the final step in a document-generation flow, after `list_templates` and (typically) `extract_sow_variables`.
- **Example user question**: *"Generate the Beta Corp SOW we just discussed."*

### Category 4: Knowledge Graph (Cosmos DB Gremlin — optional)

These four tools require `COSMOS_GREMLIN_ENDPOINT` and `COSMOS_GREMLIN_KEY` to be configured. If the graph isn't available, each returns an "unavailable" error instead of a result.

#### 11. `run_graph_query`
- **What it does**: Executes a raw Gremlin traversal against the knowledge graph and returns the results as JSON.
- **Key parameters**: `gremlin_query` — a Gremlin string.
- **When the agent uses it**: For arbitrary graph questions that don't fit the higher-level helpers below.
- **Example user question**: *"List every Technology vertex in the graph."*

#### 12. `get_client_overview`
- **What it does**: Given a client name, traverses the graph and returns all `Document`, `Project`, and `Technology` vertices connected to that client.
- **Key parameters**: `client_name`.
- **When the agent uses it**: For "tell me everything we have on Client X" questions — much faster and more complete than vector search for relationship-style queries.
- **Example user question**: *"What projects and technologies do we have for Acme Law?"*

#### 13. `find_similar_projects`
- **What it does**: Given a technology name, returns every document that uses it, plus the client each of those documents belongs to.
- **Key parameters**: `technology`.
- **When the agent uses it**: For "have we done this with X before?" questions.
- **Example user question**: *"What past projects used Filevine?"*

#### 14. `get_collection_insights`
- **What it does**: Aggregates the entire collection — total docs, unclassified docs (no client), per-client doc counts, technology counts, missing summaries, recent uploads — and asks the LLM to write a short narrative of the patterns and gaps.
- **Key parameters**: none.
- **When the agent uses it**: For collection-level questions — "what do we have?", "give me an overview", "what's missing?", "what's our most common tech?".
- **Example user question**: *"Give me a health check of the document collection."*

---

## How the Agent Decides Which Tool to Use

The decision is driven entirely by the system prompt in `core/agent/prompts.py`, which tells the LLM what each tool is for and gives explicit "use X over Y when..." rules. Some of the most important rules:

- **Cached summary first**: prefer `get_precomputed_summary` over `summarize_document` whenever possible (faster, no LLM cost).
- **Structure-then-variables for "like X" doc generation**: call `extract_document_structure` before `extract_sow_variables` so the agent knows the source sections.
- **Exhaustive mode for coverage questions**: when the user says "list all" or "what have we done" set `search_documents(exhaustive=True)` to retrieve up to 40 chunks instead of 10.
- **Graph for relationships**: prefer `get_client_overview` and `find_similar_projects` over vector search for client/technology relationship questions.

The agent loop is capped at **5 tool calls per question** (`MAX_TOOL_CALLS = 5`), so the system prompt also nudges the LLM to plan which tools to use up-front rather than chaining many small calls.

---

## A Note on PowerPoint Generation

A PowerPoint generator (`abhinav-docs/ppt_generator/`) is under active development as a separate workstream. It is **not** currently exposed as an agent tool — i.e., the assistant cannot generate slide decks from a chat message today. When the feature ships and is wired into `ALL_TOOLS`, it will be added to this reference.

---

## Capabilities That Are NOT Currently Tools

To set expectations — these are **not** agent tools today, despite being plausible features:

- **Sentiment analysis** — no sentiment tool, no sentiment field on `FileMetadata`.
- **Entity extraction as a callable tool** — entity extraction runs only at *ingestion time* (`IngestService._extract_and_save_entities`). The agent can read the cached results via `get_precomputed_summary` or `get_file_info`, but it cannot trigger fresh extraction.
- **Dynamic graph extraction as a callable tool** — same as above; runs at ingestion time only.
- **Anonymization as a per-request tool** — anonymization is a session-wide *mode* the user toggles, not a tool the agent calls per response.
- **Document reprocessing as a callable tool** — reprocessing is the `POST /api/reprocess` HTTP endpoint, used by users/admins out-of-band. The agent has no way to invoke it.
- **Free-form report generation** — the only generation path is the DOCX-template-based `generate_document` tool.
