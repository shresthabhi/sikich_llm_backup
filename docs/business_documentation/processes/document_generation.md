# Generating Documents from Templates

Create new documents (SOWs, proposals, and more) by filling a reusable template — either by filling a form yourself, or by asking the Assistant to create one "like a previous document."

---

## Business Value at a Glance
- **Cuts SOW and proposal time from hours to minutes.** A consultant goes from "I need to write this" to "here is the draft" in under a minute.
- **Same look and feel every time.** Every generated document follows the firm's standard format, language, and structure.
- **Numbers are always right.** Totals, hours, and rates are calculated by the system, so there are no math mistakes.
- **Reuse what worked before.** Past good documents become the starting point for new ones — institutional knowledge is built into every output.
- **New hires produce firm-standard documents on day one.** No need to learn "how we write SOWs" — the template enforces it.
- **Full audit trail.** Every generated document records the template used, who created it, and what inputs were given.

---

## Where to Generate Documents

Two entry points:

1. **Documents page** (`/documents`) — a form-based flow where you pick a template and fill in fields
2. **Chat page** (`/chat`) — conversational flow where you ask the Assistant to create a document

Both produce the same kind of output: a filled DOCX file stored in your library, available for download.

---

## Approach 1: The Form-Based Flow (Documents Page)

### Step 1 — Open the Documents page

Navigate to **Documents** (`/documents`) from the main menu.

> 🖼️ *[Screenshot placeholder: Documents page showing the "Generated Documents" heading, the blue "Generate New" button in the top-right with a plus icon, and a grid of previously generated documents below]*

You'll see:
- **"Generated Documents"** heading (left)
- **"Generate New"** button (blue, top-right)
- Grid of previously generated documents below (empty state: document icon + *"No generated documents"* + *"Generate a document from a template to get started"*)

Each card in the grid shows:
- **Filename** (bold, truncated if long)
- **Client name** (if stored)
- **Template ID** used (e.g., `sow_staff_augmentation_v1`)
- **Generation date**
- Action icons in the corner (Download, Delete)

### Step 2 — Click "Generate New"

A modal opens titled **"Generate Document"**.

> 🖼️ *[Screenshot placeholder: Generate Document modal with template dropdown showing "Select a template...", below it a description area, and input fields for variables]*

### Step 3 — Pick a template

The modal loads your available templates (spinner while loading). Pick one from the dropdown.

Today, the system ships with the **Staff Augmentation SOW** template (`sow_staff_augmentation_v1`). More can be added — see [Template Configuration](../configuration_and_settings/template_configuration.md).

When you select a template, a **description** appears (e.g., *"SOW for staff augmentation consulting engagements"*) along with input fields for every variable the template needs.

### Step 4 — Fill in the variables

Each field has:
- A **label** (derived from the template — e.g., *"Client Name"*)
- A **text input** with a helpful placeholder (e.g., *"What is the client name?"*)
- Optional required/optional indicator

> 🖼️ *[Screenshot placeholder: Modal with populated fields — Client Name "ACME Corp", SOW Number "075329", Effective Date "2024-05-01", Application "Litify", etc.]*

For the Staff Augmentation SOW, the fields include:
- **SOW Number** — unique ID (or leave blank for auto-generation)
- **Client Name** — the organization receiving the work
- **Client Address** — optional
- **Effective Date** — YYYY-MM-DD format
- **Application Name** — the platform (e.g., Salesforce, Litify)
- **Service Description** — what's being delivered
- **Services** — array of roles with hours and hourly rates (e.g., *"Senior Director: 15 hrs @ $450, Consultant: 60 hrs @ $250"*)
- **Sikich Contact** — name, title, email
- (+ additional fields per the template)

### Step 5 — Click "Generate"

The **"Generate"** button shows a spinner and the text *"Generating..."* while it works.

Typically takes **5–20 seconds** depending on template complexity.

When done:
- The modal closes
- A new card appears at the top of the grid showing your generated document
- Metadata is captured: client name, template ID, generation date

### Step 6 — Download or manage

From the card's action icons:
- **Download** → saves the DOCX to your computer
- **Delete** → removes the generated document (doesn't affect the template)

> 🖼️ *[Screenshot placeholder: Newly generated document card with client name "ACME Corp", template ID, and date — hover state showing Download and Delete icons]*

---

## Approach 2: The Conversational Flow (Chat)

This is often faster than the form, especially for *"like a previous document"* scenarios.

### Scenario A — From scratch

Go to **Chat** (`/chat`) in **Agent mode** and ask:

> *"Create an SOW for ACME Corp — Litify implementation, 50 hours of senior consultant time at $450/hr, effective June 1."*

The Assistant will:

1. **Plan**: confirm it will create the SOW using the right template
2. **Call `list_templates`** — verify the Staff Aug SOW template is available
3. **Ask for anything it's missing conversationally** — e.g., Sikich contact info
4. **Call `generate_document`** — produce the DOCX
5. **Return a download link** and reference to the template used

> 🖼️ *[Screenshot placeholder: Chat conversation showing the user asking "Create an SOW for ACME..." followed by the Agent's plan, then step-by-step agent reasoning, then the final response with a download link]*

### Scenario B — "Like a previous document"

This is where generation gets really efficient.

> *"Create an SOW like the Litify one but for ACME Corp — only 40 hours of consulting, starting July 1."*

The Assistant will:

1. **Plan**: I will extract the structure and variables from the Litify SOW, then generate a new one with your changes
2. **Call `extract_document_structure`** on the reference SOW — gets section outline / table of contents
3. **Show you the outline** and confirm: *"Here's what the reference document contains. I'll use this structure — anything to add or remove?"*
4. **Call `extract_sow_variables`** on the reference — pulls defaults (rates, services, scope, etc.)
5. **Summarize what was extracted and ask only for the differences** — e.g., *"I have everything from the Litify SOW. For ACME, I just need contact info and confirmation to change consulting hours from 60 to 40. Anything else?"*
6. **Call `generate_document`** with merged variables (reference defaults + your overrides)
7. **Return download link**

This 7-step pattern (visible in the agent's step display) is defined in the `PROMPT_GENERATE` section of the agent's system prompt — see [Agent Prompt Customization](../configuration_and_settings/prompt_customization.md).

### Scenario C — Financial-terms focused extraction

You can ask the Assistant to focus extraction on specific aspects:

> *"What are the financial terms in Client2_SOW.pdf?"*

The Assistant calls `extract_sow_variables` with `focus_area="financial terms"` — returns payment schedule, total value, billing rate, and invoicing terms specifically.

Available focus areas:
- `"billing and scope"` (default)
- `"project summary"`
- `"financial terms"`
- Or any custom string

---

## Deep Dive: What Happens Inside Generation

```mermaid
flowchart TD
    A["User triggers generation<br/>(form or chat)"] --> B["Template selected"]
    B --> C["Variable values<br/>collected"]
    C --> D{"Reference document<br/>provided?"}
    D -->|"Yes"| E["Extract structure +<br/>variables from reference"]
    D -->|"No"| F["Use provided<br/>values only"]
    E --> G["Merge: reference defaults<br/>+ user overrides"]
    F --> H["Fill template<br/>{{placeholders}}"]
    G --> H
    H --> I["Run calculations<br/>(e.g., total_cost = hours × rate)"]
    I --> J["Produce<br/>DOCX file"]
    J --> K["Store in cloud +<br/>create metadata record"]
    K --> L["Return download URL"]
```

### Anatomy of a template

A template is two files living together:

| File | Purpose |
|---|---|
| **The DOCX** (e.g., `templates/docx/SOW_Template_v1.docx`) | The actual Word document with `{{variable_name}}` placeholders |
| **The schema** (e.g., `templates/schemas/sow_template_schema.json`) | Defines what variables exist, their types, whether they're required, and how to prompt for them |

The schema drives:
- Which fields appear in the form modal
- What the Assistant asks for when generating via chat
- Validation (e.g., dates must be YYYY-MM-DD, amounts must be numbers)

### Variable types supported

From the current SOW schema:

| Type | Example | Rendered as |
|---|---|---|
| `string` | `"ACME Corp"` | Plain text substitution |
| `text` | Multi-paragraph description | Preserves line breaks |
| `date` | `"2024-05-01"` | Formatted per template convention |
| `number` | `42` | Numeric substitution |
| `array` | `[{role: "Consultant", hours: 40, hourly_rate: 250}, ...]` | Rendered as a table in the DOCX |
| `currency` | `$4,500` | Formatted with currency symbol |

Arrays are powerful — the services array in a SOW becomes a rate-card table with automatic totals.

### Automatic calculations

The document generator can compute fields from the variables provided. For the SOW:
- `total_hours` = sum of hours across all services
- `total_cost` = sum of (hours × hourly_rate) across services
- `installment_amount` = total_cost / number of installments

You don't enter these — they're derived at generation time. Calculation logic lives in `core/document_generation/document_generator.py`.

### Metadata captured per generated document

Every generated document stores:
- `document_id` — unique identifier
- `template_id` — which template was used
- `client_name` — the client this was for
- `document_type` — category (SOW, proposal, etc.)
- `generation_date` — timestamp
- `variables_used` — the full set of inputs (useful for audit or regenerating with edits)

All visible on the document card in the Documents page.

---

## Adding a New Template

Your admin / technical team can add templates. See [Template Configuration](../configuration_and_settings/template_configuration.md) for the full process. High-level:

1. **Design a DOCX** in Microsoft Word with `{{variable_name}}` placeholders
2. **Write a schema JSON** defining each variable (name, type, required, description, prompt)
3. **Place both files** in `templates/docx/` and `templates/schemas/`
4. **Restart the backend** — the template becomes selectable

You can also **auto-generate a template from an existing document** using the `template_analyzer.py` utility — it uses an LLM to identify placeholders and produce a schema. This is how the current SOW template was generated from a real SOW.

---

## Form vs. Chat: Which to Use

```mermaid
flowchart TD
    A["Need a new document"] --> B{"Based on a<br/>previous one?"}
    B -->|"Yes"| C["Use Chat<br/>('like X but for Y')"]
    B -->|"No"| D{"All values<br/>already known?"}
    D -->|"Yes"| E["Use form<br/>(faster)"]
    D -->|"No"| F{"Prefer guided<br/>conversation?"}
    F -->|"Yes"| G["Use Chat<br/>(conversational)"]
    F -->|"No"| H["Use form<br/>(self-paced)"]
```

| Use case | Best approach |
|---|---|
| Quick generation, all values in hand | Form |
| "Like the last Litify SOW" | Chat |
| Client-specific edits from a known baseline | Chat |
| First time using a template | Chat (the Assistant explains what's needed) |
| Repeat generation with small changes | Either — chat might be faster if extracting from a reference |
| Batch creating many similar documents | Form (one-at-a-time) or write a script against the API |

---

## Deep Dive: The Agent's Generation Workflow

When you ask the Agent to generate a document, it follows a structured workflow defined in the `PROMPT_GENERATE` section of the agent prompt:

1. **`search_documents`** — find similar past documents to use as reference
2. **`extract_document_structure`** — get the section outline of the best match
3. **Present outline to user** as a checklist — *"Here are the sections in the reference. Anything to add or remove?"*
4. **`extract_sow_variables`** — extract default values from the reference
5. **Ask only for what's changing** — not the full form
6. **`list_templates`** — confirm the target template
7. **`generate_document`** with merged variables (reference + user overrides)
8. **Provide download link** and reference to the original

This is a **"subtract from the reference"** pattern — you state what's different, the Assistant fills in everything else from the most similar past document.

### When the Agent asks for clarification

The Assistant may ask for:
- **New client information** (name, address, contact)
- **Scope changes** (different hours, different services, different application)
- **Date updates** (new effective date)
- **Overrides for specific fields** (e.g., a different rate for this engagement)

It will NOT ask for things already in the reference — that's the whole point of using one.

---

## Example Walkthroughs

### Example 1 — Form flow, clean generation

1. Go to Documents → click **Generate New**
2. Select **Staff Augmentation SOW**
3. Fill fields:
   - Client Name: `ACME Corp`
   - SOW Number: *(leave blank — auto-generated)*
   - Effective Date: `2024-06-01`
   - Application: `Litify`
   - Services: `Senior Director: 15 hours @ $450, Consultant: 40 hours @ $250`
   - Sikich Contact: `Jane Smith, Director, jsmith@sikich.com`
4. Click **Generate**
5. 15 seconds later, modal closes; new card appears with client *"ACME Corp"* and today's date
6. Click the download icon → `ACME_Corp_SOW_075329.docx` downloads

### Example 2 — Chat flow, from a reference

1. Go to Chat in Agent mode
2. Type: *"Create an SOW like Client_2_Litify_SOW.pdf but for ABC Legal, 25 hours of consulting, starting July 15"*
3. Agent's plan appears: *"I will extract the structure and variables from the reference, then generate."*
4. Agent steps execute (visible in the thinking panel):
   - Structure extracted (6 sections)
   - Variables extracted (client, services, rates, contact)
5. Agent asks: *"I have everything from the reference. For ABC Legal, I need their contact info and I'll change consulting hours from 60 to 25. Anything else?"*
6. You reply: *"Jane Doe, General Counsel, jdoe@abclegal.com"*
7. Agent generates → returns download link
8. Total time: ~45 seconds for a complete document

---

## Why This Matters

### Time savings

| Manual process | Assistant-generated |
|---|---|
| Open past SOW → copy → paste into new file → find/replace client info → manually update tables → proofread | Ask in English, review, download |
| 30–60 minutes per SOW | 30–60 seconds per SOW |
| Prone to missed find/replace mistakes | Consistent structure every time |
| Different authors use different conventions | Single source of truth (the template) |

### Consistency and compliance

- **Every generated SOW looks the same** — same sections, same formatting, same standard language
- **Calculations are deterministic** — total_cost is computed, never manually typed
- **Required fields are enforced** — you can't forget the effective date
- **Audit trail** — every document stores which template and variables were used

### Strategic reuse of past work

The **"generate like a previous document"** pattern captures your firm's tacit knowledge:
- Rates used historically become visible and comparable
- Scope language that worked before becomes reusable
- New-hire consultants produce the same quality SOW as experienced ones
- The library of past work compounds — more references = better defaults

### Business impact in practice

| Without template generation | With template generation |
|---|---|
| Consultants spend hours on document boilerplate | Consultants spend minutes; focus on the deal |
| Inconsistent pricing tables across SOWs | Standardized structure with explicit rates |
| Onboarding takes weeks to learn "how we write SOWs" | New-hire can produce a compliant SOW on day one |
| No easy way to learn from past engagements | Every SOW is a starting point for the next |
| Document errors slip through (wrong name, wrong date) | Required fields prevent most errors |

---

## What Can Go Wrong

| Issue | What you'll see | What to do |
|---|---|---|
| **No templates available** | *"No templates available."* in the modal | Admin needs to add a template pair (DOCX + schema) to `templates/`. See [Template Configuration](../configuration_and_settings/template_configuration.md) |
| **Generation fails with an error** | Red error text below the Generate button | (a) Check required fields, (b) verify date format is YYYY-MM-DD, (c) retry — transient errors happen |
| **Fields missing from the form** | Expected variables don't appear | The template schema may be outdated. Admin should re-sync the JSON |
| **DOCX output has `{{variable_name}}` still visible** | Placeholder not replaced | The DOCX and schema are out of sync — the DOCX references a variable the schema doesn't define, or vice versa |
| **Wrong total in generated SOW** | Hours × rate doesn't match expected total | Check the services array — each entry needs `role`, `hours`, `hourly_rate`. The calculation formula lives in `document_generator.py` |
| **Agent asks questions the form wouldn't** | Chat mode is slower than expected | Normal if the Agent can't find a good reference. Provide a reference filename explicitly or use the form |
| **Agent generates but the wrong reference was used** | Downloaded SOW has fields from a different engagement | Provide the exact reference filename in your request: *"like Client_2_Litify_SOW.pdf"* — not *"like the Litify one"* |
| **Download doesn't work** | Download button does nothing | The generated file may have been deleted. Re-generate |
| **`extract_sow_variables` returns junk** | Agent reports odd values | The reference document chunks were misclassified. Try `focus_area="financial terms"` or provide a different reference |
| **Generated document has formatting issues** | Tables broken, bullet lists misaligned | The DOCX template itself has formatting problems. Edit the DOCX (not the schema) to fix |
| **Auto-generated SOW number collides** | Error about duplicate ID | Enter an explicit SOW number |

### Tips for better generation

- **Use Chat for edits, form for cleanliness** — Chat shines when you're adjusting from a reference
- **Reference exact filenames** — *"like Client_2_Litify_SOW.pdf"* beats *"like the Litify one"*
- **Review before sending** — generated documents are first drafts. Always proofread the financial terms and legal language
- **Save good SOWs back to the library** — they become future reference defaults
- **Standardize on one template** — don't create 5 slightly different SOW templates; a single template with optional sections is easier to maintain
- **Validate dates** — the system accepts any string in most fields; wrong date formats cause ugly output
- **Keep the DOCX template simple** — complex nested tables break; straightforward layouts render reliably

---

## Related

- [Template Configuration](../configuration_and_settings/template_configuration.md) — creating and maintaining templates
- [Chat](ai_question_answering.md) — how Agent mode drives the conversational flow
- [AI Agent Mode](ai_agent_mode.md) — the 14 tools the Agent uses (including `extract_sow_variables`, `extract_document_structure`, `list_templates`, `generate_document`)
- [Template System](../capabilities/template_system.md) — capabilities overview
- [Document Upload](document_upload.md) — getting reference documents into the library so the Agent can use them
