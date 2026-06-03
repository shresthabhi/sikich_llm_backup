# Uploaded-Template Document Generation — Design

> How the dynamic uploaded-template feature keeps **chat ⇄ variables sidebar ⇄
> preview ⇄ downloaded `.docx`** in sync. Read this before adding a new template
> or touching the fill pipeline. (Out of scope: the PPTX subsystem and the old
> static SOW template — both unrelated to this design.)

## The one rule

There is **one source of truth** for values and **one fill pipeline**. Editing
anywhere updates everywhere, and the preview is WYSIWYG: the downloaded document
looks exactly like the preview because both render from the *same* backend
function.

## Canonical value model

`variables: { variable_id → value }` (React state in `TemplateGeneratePage.tsx`).
Per variable type:

| Type | Stored value |
|------|--------------|
| string / number / date / currency / choice / text | `string` |
| conditional | `"yes"` / `"no"` |
| table | `{ headers: string[], rows: string[][] }` — cells are **free-text strings**, row count is **dynamic** |

Cells are never hard-validated. Chat extraction normalizes worded numbers to
digits *by intent* (a count-like column → `"three"` becomes `"3"`; a plain text
field is left as written), but the result is always stored as a string.

## Single shared fill pipeline

`core/services/template_service.py :: _render_filled_document(doc, variables,
schema, placeholder_map)` performs ALL replacements (scalars, conditionals,
tables, textboxes, headers/footers) on a python-docx `Document` in place.

- `generate_from_template` calls it, then saves the `.docx`.
- `get_template_preview` calls it on a copy, then renders HTML **from the filled
  doc**.

Same function → identical output → preview == download by construction. Variables
with no value are left untouched, so their `{{...}}` placeholders survive: the
preview renders those as click-to-highlight `data-var-id` spans, and partial /
blank generation leaves them per the template's own intent.

`placeholder_map` (variable_id → list of raw placeholder texts) and
`table_columns` (schema) drive what gets rendered where. `_build_replacement_map`
turns the canonical values into a `{{placeholder}} → value` map; scalars/conditionals
substitute inline.

### Two table layouts (both supported)

A table-typed variable can be authored in the `.docx` in either of two ways. The
fill pipeline auto-detects which and routes accordingly:

1. **Adjacent-table** — a paragraph holding a single `{{table …}}` placeholder,
   immediately followed by a Word table with a header row + one template data
   row. `_populate_adjacent_table` clones the template row once per `rows` entry.
   *(The LegalTech SOW template uses this.)*
2. **In-cell repeated** — a static Word table whose data-row cells each contain a
   column placeholder (e.g. row cells `{{Record Types}}` | `{{Record Count}}`,
   repeated down N rows). `_fill_intable_table_vars` detects placeholders living
   *inside* table cells, grows/shrinks the data rows to match the longest filled
   column, and fills each cell positionally (`row i` cell ← `rows[i][col]`).
   Columns whose variable has no value keep their `{{…}}` placeholder. Vars
   handled this way are excluded from the adjacent-table path so they are not
   wiped. *(The Archive "Record Types / Record Count" table uses this — note its
   two columns are two separate single-column table variables sharing one
   physical table; the frontend keeps their row counts in sync.)*

Detection is by location: if a table var's placeholder text appears inside any
table cell it is treated as in-cell; otherwise it is adjacent. Get this wrong and
the placeholder is wiped with nothing written → blank cells in **both** preview
and download (since they share the pipeline).

## Preview is live, not patched

`TemplatePreview.tsx` POSTs the current `variables` to
`POST /templates/{id}/preview` (debounced ~300ms) and re-renders the returned
HTML on every change. There is **no client-side DOM patching** — that path used
to drift from the python-docx renderer and is gone. Keep only the
highlight/click-by-`data-var-id` effects.

## Editing surfaces

- **Sidebar** (`VariableStatusPanel.tsx`): scalars inline-edit; conditionals use
  an Include/Exclude toggle; **tables use a per-cell grid** with Add row / Remove
  row. Every table edit emits the full `{headers, rows}` object. Manual sidebar
  edits are always unrestricted.
- **Chat** (`interpret_message`, smart model): strict, schema-driven extraction.

## Chat-overwrite conflict prompt

When chat proposes a value for an **already-filled** variable that **differs**
from the current value, the backend does NOT auto-apply it — it returns a
`conflicts` list `[{ variable_id, display_name, old_value, new_value }]`.
Non-conflicting new/unchanged values apply immediately. The UI shows a per-variable
**Accept / Reject** prompt. Manual sidebar edits never trigger this (they don't
route through `interpret_message`).

## Adding a new template — checklist

1. **Upload** the `.docx` (`POST /templates/upload`). Author placeholders as
   `{{Display Name}}`; for a table use **either** layout (see "Two table
   layouts"): a `{{table …}}` placeholder paragraph directly above an empty Word
   table (adjacent), **or** a static table whose data-row cells each hold the
   column placeholder (in-cell).
2. The **analyzer** detects placeholders and infers types/`table_columns`; the
   schema is stored. Adjust labels/types/required via
   `PATCH /templates/{id}/variables` if needed.
3. Nothing else to wire: chat, sidebar, preview, and download all read the same
   canonical `variables` and share `_render_filled_document`.

## Tests

`tests/test_template_service.py` covers: shared-pipeline scalar fill + unfilled
survival, preview==download identity, table round-trip `{headers, rows}`, the
number-word / ordered-row prompt rules, chat-overwrite conflict detection, and the
in-cell table fill (positional fill, dynamic row growth, partial column, all-blank
survival).
