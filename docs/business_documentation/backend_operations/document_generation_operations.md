# Document Generation Operations: Behind the Scenes

When you create a document from a template — either through the form or conversationally via the Agent — a coordinated pipeline runs to resolve variables, validate inputs, fill the template, compute derived values, and store a full audit record. This guide explains every stage.

For the user-facing workflow, see [Document Generation](../processes/document_generation.md). For configuration, see [Template Configuration](../configuration_and_settings/template_configuration.md).

---

## The Big Picture

```mermaid
flowchart LR
    A["📝 User trigger"] --> B["🗂️ Template load"]
    B --> C["📋 Variable resolution"]
    C --> D["Validation"]
    D --> E["🧮 Calculations"]
    E --> F["📄 DOCX fill"]
    F --> G["☁️ Store + metadata"]
    G --> H["🔗 Return download link"]

    style A fill:#e1f5ff
    style H fill:#c8e6c9
```

**Business value of the pipeline approach:**

- **Consistency** — every document follows the same structure, formatting, and calculation logic
- **Auditability** — every generation records which template and inputs were used
- **Reusability** — one template drives both form-based and conversational flows
- **Speed** — 30–60 seconds end-to-end replaces 30–60 minutes of manual copy-paste-edit
- **Error reduction** — required fields are enforced; calculations are deterministic

---

## Two Entry Points, One Pipeline

```mermaid
flowchart TD
    A["Form submission<br/>(Documents page)"] --> Z["Shared generation pipeline"]
    B["Agent tool call<br/>(Chat page)"] --> Z
    Z --> C["Same output:<br/>DOCX file + metadata record"]

    style Z fill:#fff9c4
    style C fill:#c8e6c9
```

| Entry point | Variable source | Best for |
|---|---|---|
| **Form (Documents page)** | User types each field | First-time generation; standalone documents |
| **Chat (Agent `generate_document` tool)** | Extracted from reference docs + user overrides | "Like the last X but for Y" requests |

**Business value of sharing one pipeline:**
- The DOCX output, metadata, and download URL are identical regardless of trigger — one shape of result to document, audit, and support
- Changes to the template or calculation logic roll out to both flows at once
- Analytics ("how many SOWs did we generate this quarter?") work across both surfaces

---

## Stage 1: Template Loading

**What happens:** The system retrieves the template by ID. A template is a **two-file pair**:

| File | Purpose |
|---|---|
| `templates/docx/<name>.docx` | The Word document with `{{variable_name}}` placeholders |
| `templates/schemas/<name>.json` | The variable schema — types, required/optional, descriptions, prompt text |

```mermaid
flowchart LR
    A["template_id"] --> B["Lookup in<br/>DOCGEN_TEMPLATES_TABLE"]
    B --> C["Load DOCX file"]
    B --> D["Load schema JSON"]
    C --> E["In-memory<br/>template object"]
    D --> E

    style E fill:#fff9c4
```

**Why two files instead of one embedded template:**
- Non-technical users can edit the DOCX directly in Microsoft Word
- Developers can evolve the schema independently (e.g., add a new required field) without touching the DOCX
- Version control diffs stay readable (schema diffs are human-readable JSON; DOCX changes are reviewed in Word)

**Business value:**
- **Lower cost to add/edit templates** — editing a Word document is a ~15-minute task; no developer time needed
- **Safer evolution** — schema updates without DOCX changes (e.g., marking a field optional) don't risk breaking formatting
- **Collaborative template authoring** — legal/ops teams design the DOCX, engineering wires up the schema

---

## Stage 2: Variable Resolution

**What happens:** The system builds the final `variables` dictionary that will populate the template. Resolution differs by entry point:

### Form path

```mermaid
flowchart LR
    A["User fills form"] --> B["Form sends<br/>{field: value} dict"]
    B --> C["Variables dict<br/>ready"]
    style C fill:#c8e6c9
```

### Agent path ("generate like a previous document")

```mermaid
flowchart TD
    A["Agent call"] --> B["extract_document_structure<br/>on reference"]
    B --> C["Show outline<br/>to user"]
    C --> D["extract_sow_variables<br/>on reference"]
    D --> E["Reference defaults"]
    E --> F["Merge with<br/>user overrides"]
    F --> G["Variables dict ready"]
    style G fill:#c8e6c9
```

**"Merge" rule**: user overrides always win. The reference provides defaults; anything the user states explicitly replaces the default.

**Business value of the "subtract from reference" pattern:**
- A consultant asking *"Create an SOW like Client-2's but for ACME, 40 hours instead of 60"* provides only the delta
- Rates, scope language, boilerplate sections — all reused automatically, with no copy-paste
- Past work compounds: every good SOW becomes a higher-quality starting point for the next one
- New consultants produce firm-standard documents on day one

---

## Stage 3: Validation

**What happens:** Each variable is checked against its schema definition.

| Check | Example | If it fails |
|---|---|---|
| **Required field presence** | `client_name` missing | Return error: *"Missing required field: client_name"* |
| **Type match** | `effective_date` is not a valid date | Return error: *"effective_date must be YYYY-MM-DD"* |
| **Array shape** | `services` entry missing `hourly_rate` | Return error pointing to the row |
| **Enum constraints** | `document_type` not in allowed list | Return error with the valid options |

```mermaid
flowchart LR
    A["Variables dict"] --> B{"All required<br/>present?"}
    B -->|"No"| C["Return error"]
    B -->|"Yes"| D{"Types match?"}
    D -->|"No"| C
    D -->|"Yes"| E["Pass to calculations"]

    style C fill:#ffcdd2
    style E fill:#c8e6c9
```

**Business value:**
- **Catches errors before they become client-visible** — a missing effective date is flagged now, not after the SOW has been emailed
- **Enforces firm standards** — if policy says every SOW must have an address, the template enforces it universally
- **Clear error messages** — users self-correct without needing support

---

## Stage 4: Derived Calculations

**What happens:** The generator computes values the user didn't type directly. For the current Staff Augmentation SOW template:

| Derived field | Formula | Why |
|---|---|---|
| `total_hours` | Sum of `hours` across all services | Appears in summary table; derivable means no typos |
| `total_cost` | Sum of (`hours` × `hourly_rate`) across services | Central financial figure; must be exact |
| `installment_amount` | `total_cost` ÷ number of installments | Used in the payment schedule section |
| Dates derived from effective date | e.g., due-date calculations | Keeps payment schedules consistent with the header date |

**Why these are computed, not typed:**
- A human typing $4,500 when the real total is $4,750 is an invoicing error — the firm either loses money or has an awkward correction
- Deterministic calculation means two people running the same inputs produce the exact same output
- When rates or hours change later, the calc re-runs; no cross-field edit to forget

```mermaid
flowchart LR
    A["Variables in"] --> B["services = [<br/>  {role, hours, rate},<br/>  ...<br/>]"]
    B --> C["total_hours =<br/>sum(hours)"]
    B --> D["total_cost =<br/>sum(hours × rate)"]
    C --> E["Enrich<br/>variables dict"]
    D --> E
    E --> F["Ready to fill<br/>template"]

    style F fill:#c8e6c9
```

**Business value:**
- **Revenue accuracy** — no manual math means no underbilling or overbilling
- **Client trust** — line items reconcile with totals; no "off by a rounding error" moments
- **Audit defensibility** — the formula is the formula; two auditors checking the same SOW get the same number

---

## Stage 5: DOCX Fill

**What happens:** The template DOCX is opened, every `{{variable_name}}` placeholder is substituted, and array variables are rendered as tables with one row per entry.

```mermaid
flowchart TD
    A["Open DOCX template"] --> B["Scan for<br/>{{placeholders}}"]
    B --> C{"For each placeholder..."}
    C -->|"Simple string / number"| D["Replace with value"]
    C -->|"Array type"| E["Build table<br/>with one row per entry"]
    C -->|"Currency type"| F["Format with $ and commas"]
    C -->|"Date type"| G["Format per template convention"]
    D --> H["Save filled DOCX<br/>(in memory)"]
    E --> H
    F --> H
    G --> H

    style H fill:#c8e6c9
```

**Variable types and rendering:**

| Schema type | Example input | How it appears in DOCX |
|---|---|---|
| `string` | `"ACME Corp"` | Plain text |
| `text` | Multi-paragraph description | Preserves line breaks |
| `date` | `"2024-05-01"` | Formatted per template (e.g., "May 1, 2024") |
| `number` | `42` | Numeric substitution |
| `currency` | `4500` | `$4,500.00` |
| `array` | `[{role, hours, rate}, ...]` | Renders as a table with auto-computed totals |

**Business value of typed rendering:**
- **Currency formatting is consistent** — every SOW shows totals the same way, regardless of who generated it
- **Tables are reliable** — rate-card sections render with proper alignment and borders every time
- **Multi-paragraph text is preserved** — scope descriptions don't collapse into a single line

---

## Stage 6: Storage and Metadata

**What happens:** The filled DOCX is persisted to cloud storage, and a metadata record is written describing what was generated.

```mermaid
flowchart LR
    A["Filled DOCX<br/>(in memory)"] --> B["Upload to<br/>Blob Storage"]
    A --> C["Build metadata<br/>record"]
    C --> D["Save to<br/>FileMetadata table"]
    B --> E["Generate SAS URL<br/>(download link)"]
    D --> E

    style E fill:#c8e6c9
```

### Metadata captured per generated document

| Field | Why stored |
|---|---|
| `document_id` | Unique ID for tracking, delete, re-download |
| `template_id` | Which template was used (enables analytics: "which templates are most popular?") |
| `client_name` | Quick filtering on the Documents page |
| `document_type` | Category tag (SOW, proposal, etc.) |
| `generation_date` | Timestamp for sorting and lifecycle management |
| `variables_used` | Full snapshot of the inputs — enables "regenerate with small changes" |

**Business value of full-input capture (`variables_used`):**
- **Regeneration from scratch** — rates changed? Open the record, tweak one value, regenerate. No re-typing the whole form.
- **Audit trail** — proves what the document said at generation time
- **Analytics** — "average engagement size in Q1" becomes a SQL query over `variables_used`, not a manual spreadsheet exercise
- **Template upgrade migration** — when a template evolves, prior inputs can be replayed into the new version

---

## Stage 7: Return Download Link

**What happens:** A time-limited, secure download URL (SAS URL) is returned to the user.

| Property | Why |
|---|---|
| **Time-limited** | Links expire after a configured duration (minimizes exposure if leaked) |
| **Per-request** | Each download generates a fresh link; no long-lived "forever" URLs |
| **Direct-from-storage** | Streams from cloud storage, not through the API — fast and cheap |

**Business value:**
- **Security** — sensitive documents aren't exposed via permanent URLs
- **Performance** — large DOCX files download directly, not via application servers
- **Deletability** — if a document is deleted, outstanding links stop working within the expiry window

---

## End-to-End Timeline

```mermaid
gantt
    title Document Generation Timeline
    dateFormat YYYY-MM-DD
    axisFormat %M:%S

    Template lookup              :lookup, 2024-01-01 00:00:00, 1s
    Variable resolution (form)   :resolve, 2024-01-01 00:00:01, 1s
    Validation                   :validate, 2024-01-01 00:00:02, 1s
    Calculations                 :calc, 2024-01-01 00:00:03, 1s
    DOCX fill                    :fill, 2024-01-01 00:00:04, 5s
    Upload + metadata save       :store, 2024-01-01 00:00:09, 2s
    Return download link         :done, 2024-01-01 00:00:11, 1s
```

**Form flow total**: ~10–15 seconds from submit to download link.

**Agent (reference-based) flow total**: ~30–60 seconds (adds structure extraction, variable extraction, and clarification Q&A).

---

## The Agent's Tools (Generation Workflow)

When the Agent handles a generation request, it orchestrates four tools:

```mermaid
flowchart TD
    A["User: 'Create SOW<br/>like X but for Y'"] --> B["search_documents<br/>find X"]
    B --> C["extract_document_structure<br/>get X's section outline"]
    C --> D["Present outline<br/>to user"]
    D --> E["extract_sow_variables<br/>pull defaults from X"]
    E --> F["Ask only for<br/>what's changing"]
    F --> G["generate_document<br/>produce DOCX"]
    G --> H["Return download link"]

    style G fill:#fff9c4
    style H fill:#c8e6c9
```

| Tool | What it does | Business value |
|---|---|---|
| `search_documents` | Find the reference the user mentioned | Lets users ask naturally ("the Litify SOW") without filenames |
| `extract_document_structure` | Read H1/H2/H3 headers from indexed chunks | Shows reviewer the outline before generation — catches scope mismatches early |
| `extract_sow_variables` | LLM extraction of rates, scope, client info | Turns institutional knowledge (past SOWs) into reusable defaults |
| `generate_document` | Calls the pipeline above | Produces the final DOCX |

**Business value of the tool orchestration:**
- **Transparency** — each step is visible in the Agent's thinking panel; reviewers see exactly what the reference contributed
- **Interruption points** — the user can correct the outline or the extracted variables before generation
- **Focused clarification** — the Agent asks only for the delta, respecting the user's time

See [AI Agent Mode](../processes/ai_agent_mode.md) for the full tool reference.

---

## What Can Go Wrong & Recovery

| Issue | Cause | What You See | Recovery |
|---|---|---|---|
| **Template not found** | Template ID doesn't match any registered template | *"Template {id} not found"* error | Check `list_templates` output; re-register template if missing |
| **Required field missing** | User skipped a required field | Validation error with field name | Fill the field, resubmit |
| **Placeholder not replaced** | DOCX references a variable the schema doesn't define | `{{variable_name}}` visible in output | Sync DOCX and schema — either add to schema or remove from DOCX |
| **Wrong total in SOW** | Services array has malformed entries | Math doesn't match | Check each services entry has `role`, `hours`, `hourly_rate` |
| **Array rendered as text, not table** | DOCX template lacks table placeholder for the array | Array shows as concatenated string | Edit DOCX to add the table template region |
| **Download link expired** | SAS URL past expiry | "Access denied" on download | Click the document card again to regenerate the link |
| **Calculation uses wrong formula** | Template-specific formula not updated after policy change | Total doesn't reflect current rate card | Update calculation logic in `document_generator.py` |
| **Agent used wrong reference** | Ambiguous user request ("the Litify one") | Generated doc has fields from a different engagement | Specify exact filename in the request |
| **Template loads slowly** | Large DOCX with many images | Generation takes 20+ seconds | Expected; optimize DOCX size if critical |

---

## Key Takeaways

**Deterministic** — same inputs always produce the same output

**Auditable** — every generation captures template, inputs, and timestamp

**Fast** — 10–60 seconds end-to-end vs. 30–60 minutes manually

**Error-resistant** — required fields enforced, calculations computed

**Reusable** — past documents become reference defaults

**Consistent** — every document follows firm standard formatting and structure

**Secure** — time-limited download links, stored in secure cloud storage

---

## Related

- [Document Generation (User Guide)](../processes/document_generation.md) — form and chat flows
- [Template Configuration](../configuration_and_settings/template_configuration.md) — adding and editing templates
- [Template System (Capabilities)](../capabilities/template_system.md) — conceptual overview
- [AI Agent Mode](../processes/ai_agent_mode.md) — the tools the Agent uses
- [AI Tools Reference](../capabilities/ai_tools_reference.md) — full list of 14 tools
