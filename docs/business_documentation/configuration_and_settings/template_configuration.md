# Template Configuration

How document generation templates are structured and how to add or modify them. Everything here reflects what actually exists in `templates/` at the project root.

---

## Business Value at a Glance

| Capability | Business value |
|---|---|
| **Two-file template (DOCX + schema)** | Word users edit the document; engineering doesn't need to be involved in copy changes |
| **Schema drives both form and chat flows** | One template definition powers two surfaces — no duplication |
| **Add a template = add two files + restart** | New SOW types, proposal styles, or contracts go live without code changes |
| **Auto-template-from-DOCX utility** | A real engagement document can be turned into a reusable template in minutes — captures institutional formatting automatically |
| **Versioned templates** | Old generated documents stay tied to the template they used — auditable trail of "this is what we sent at the time" |

Bottom line: templates are how the firm scales good document writing. Each new template is a new product capability.

---

## What Exists Today

```
templates/
└── schemas/
    └── sow_template_schema.json
```

**One template is configured**: a Staff Augmentation Statement of Work (`sow_staff_augmentation_v1`).

The DOCX file itself (`templates/docx/SOW_Template_v1.docx`) is referenced by the schema but is not present in the current checkout — it's expected to be placed there for generation to work end-to-end.

---

## How Templates Are Organized

Each template is a pair of files:

| File | What it is |
|---|---|
| `templates/docx/<name>.docx` | The actual Microsoft Word template with placeholder markers (like `{{client_name}}`) |
| `templates/schemas/<name>_schema.json` | JSON definition of what variables the template needs and how to prompt for them |

Both files are needed. The schema tells the agent what information to collect; the DOCX is what gets filled in and returned to the user.

---

## The Templates Directory Location

`settings.py:89` hardcodes:
```python
self.templates_dir = "templates"
```

This is **not** configurable via env. The directory is resolved relative to the backend's working directory. If you need to move it, you'd edit this line.

---

## The DOCGEN_TEMPLATES_TABLE Env Var

```env
DOCGEN_TEMPLATES_TABLE=docgentemplates   # default
```

This controls the **Azure Table Storage table name** used for template metadata/discovery. The actual template files always come from the `templates/` directory on disk — the Table Storage entry points to them.

Only change this if migrating to a new storage environment.

---

## Anatomy of a Schema File

Here's the actual structure, from `templates/schemas/sow_template_schema.json`:

```json
{
  "template_id": "sow_staff_augmentation_v1",
  "name": "Staff Augmentation Statement of Work",
  "description": "SOW for staff augmentation consulting engagements",
  "version": "1.0",
  "doc_type": "docx",
  "template_file": "templates/docx/SOW_Template_v1.docx",
  "extracted_from_document": "Client 2 - Litify Sikich Staff Aug SOW 075328 v3.pdf",
  "variables": [
    {
      "name": "sow_number",
      "type": "string",
      "required": true,
      "description": "Unique SOW number (e.g., 075328)",
      "prompt": "What is the SOW number? (Leave blank for auto-generation)"
    },
    ...
  ]
}
```

### Top-level fields

| Field | Purpose |
|---|---|
| `template_id` | Unique ID used by the agent to pick the template |
| `name` | Human-readable name shown in listings |
| `description` | One-line purpose statement |
| `version` | Used for change tracking |
| `doc_type` | `"docx"` (only supported type currently) |
| `template_file` | Relative path from project root to the DOCX |
| `extracted_from_document` | Optional: the source document this template was modeled on |
| `variables` | Array of variable definitions |

### Variable definition fields

Each entry in the `variables` array has:

| Field | Purpose |
|---|---|
| `name` | Variable key (matches `{{name}}` placeholder in the DOCX) |
| `type` | `string`, `text`, `date`, `number`, `array`, `currency` |
| `required` | `true` or `false` — whether the agent must collect this |
| `description` | What the value represents |
| `prompt` | Question the agent asks the user to collect the value |

For `type: "array"`, the schema also includes an `item_schema` describing each item's structure. For the SOW template, `services` is an array of `{ role, hours, hourly_rate }`.

---

## How a Template Gets Used

```mermaid
sequenceDiagram
    actor User
    User->>Agent: "Create an SOW for ACME"
    Agent->>list_templates: Discover templates
    list_templates-->>Agent: [sow_staff_augmentation_v1, ...]
    Agent->>User: "I'll use the Staff Aug SOW template. I need..."
    Agent->>User: Collects variables per schema (conversationally)
    User-->>Agent: Provides values
    Agent->>generate_document: template_id + variables
    generate_document->>DOCX: Opens template, fills placeholders
    DOCX-->>generate_document: Filled document
    generate_document->>BlobStorage: Uploads filled DOCX
    generate_document-->>Agent: Returns download URL
    Agent-->>User: "Here's your SOW: [link]"
```

---

## Adding a New Template

### 1. Create the DOCX
- Use Microsoft Word.
- Use placeholder syntax your code expects. For this codebase, the DOCX generator uses `{{variable_name}}` placeholders matched to the schema's `name` field.
- Save as `templates/docx/<your_template>.docx`.

### 2. Create the schema
- Create `templates/schemas/<your_template>_schema.json`
- Fill in all top-level fields
- Define every variable the DOCX references

Example for a "proposal" template:

```json
{
  "template_id": "proposal_v1",
  "name": "Client Proposal",
  "description": "Standard proposal template for new client engagements",
  "version": "1.0",
  "doc_type": "docx",
  "template_file": "templates/docx/Proposal_v1.docx",
  "variables": [
    {
      "name": "client_name",
      "type": "string",
      "required": true,
      "description": "Client organization name",
      "prompt": "What is the client name?"
    },
    {
      "name": "proposal_date",
      "type": "date",
      "required": true,
      "description": "Date of the proposal",
      "prompt": "What is the proposal date? (YYYY-MM-DD)"
    },
    {
      "name": "total_value",
      "type": "currency",
      "required": true,
      "description": "Total proposal value",
      "prompt": "What is the total proposal value?"
    }
  ]
}
```

### 3. Restart backend
Templates are discovered at startup via the `list_templates` tool.

### 4. Test
Ask the agent: `"Create a <your template name>"`. The agent should call `list_templates`, find your new template, and start collecting variables per the schema.

---

## Helper: Extracting a Template From a Reference Doc

The codebase has `core/document_generation/template_analyzer.py`, which uses an LLM prompt to analyze an existing DOCX and extract variable definitions. This is how `sow_staff_augmentation_v1` was generated from the source Litify SOW.

To use this on a new reference document, you'd invoke the analyzer via code or a script (not exposed as an API endpoint by default). The prompt that drives this is in `template_analyzer.py` (lines 441–477) — you can tune it to match your domain's conventions.

---

## Variable Extraction From Existing Docs

At query time, the agent uses `extract_sow_variables` to pull variable values from a *reference document* when the user says "like X" or "similar to Y". The prompt that drives this is in `core/document_generation/variable_collector.py:104–117`.

This lets the agent fill in defaults from a past SOW when creating a new one, so the user only needs to provide what's changing.

### Focus area parameter
`extract_sow_variables` takes a `focus_area` argument:
- `"billing and scope"` (default)
- `"project summary"`
- `"financial terms"`
- Any custom string

The agent passes different focus areas for different questions. This affects both the search query used to find relevant chunks AND the extraction prompt.

---

## Variable Types Supported

From the SOW schema, these types are in active use:

| Type | Example | DOCX behavior |
|---|---|---|
| `string` | `"ACME Corp"` | Plain text substitution |
| `text` | Multi-paragraph text | Preserves line breaks |
| `date` | `"2024-04-21"` | Formatted per template convention |
| `number` | `42` | Numeric substitution |
| `array` | `[{"role": "Sr Dir", "hours": 15, "hourly_rate": 450}, ...]` | Typically rendered as a table in the DOCX |
| `currency` | `"$450"` or `4500.00` | Formatted with currency symbol |

Array types use `item_schema` to define the shape of each element.

---

## Hardcoded Calculations

The SOW schema references calculated fields like `total_hours` and `total_cost`. These are computed from the `services` array items (hours × hourly_rate). The calculation logic is **not** in the schema — it's in the document generator code.

If you need new calculated fields, you'd add them in `core/document_generation/document_generator.py`.

---

## What You Cannot Configure Via Schemas

- ❌ Arbitrary business logic in schemas (no expressions/formulas in JSON)
- ❌ Custom validation beyond `required: true/false`
- ❌ Multi-file outputs per template
- ❌ Non-DOCX output formats (DOCX only today — `doc_type: "docx"` is the only supported value)

All of these require code changes in `core/document_generation/`.

---

## Common Scenarios

### "I want to add an MSA template"
1. Create `templates/docx/MSA_v1.docx` with `{{placeholder}}` markers
2. Create `templates/schemas/msa_schema.json` with matching variable defs
3. Restart backend
4. Test by asking the agent to create an MSA

### "The SOW template should have an optional appendix section"
- Add a new variable with `required: false`:
  ```json
  {
    "name": "appendix_content",
    "type": "text",
    "required": false,
    "description": "Optional appendix content",
    "prompt": "Any appendix content to include? (Optional)"
  }
  ```
- Add conditional rendering in the DOCX for this variable (the DOCX library used must support conditionals — check `document_generator.py`)

### "The agent is collecting too much info before generating"
- Review the schema: which variables are `required: true` that could be `false`?
- Mark optional variables accordingly; the agent will skip collecting them unless user provides them proactively

### "I want to change what 'focus_area = financial terms' extracts"
- Edit the extraction prompt in `core/document_generation/variable_collector.py`
- The mapping between `focus_area` string and the specific prompt variant lives there
