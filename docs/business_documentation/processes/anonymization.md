# Anonymizing Your Documents

Create an anonymized knowledge base so you can share insights and experience across clients without ever exposing who those clients are.

---

## Business Value at a Glance
- **Share experience, not identity.** Talk publicly about "12 similar engagements" without naming any client.
- **Unlocks marketing and sales material.** Past project content becomes safe to use in pitches, case studies, and blog posts.
- **One library, two views.** The same documents power internal work (full detail) and external communication (anonymized) — no duplicate data entry.
- **Defensible to compliance.** Every redaction is the result of a documented human decision, with a full audit trail.
- **Stable across time.** The same client always becomes the same placeholder, so anonymized analytics still tell a coherent story.
- **Reversible if needed.** Authorized reviewers can look up which placeholder maps to which real name for audit purposes.

---

## Where to Anonymize

Navigate to the **Anonymization** page (`/anonymization`) from the main menu.

> 🖼️ *[Screenshot placeholder: Anonymization page header with the description "Manage names for document anonymization. Extract candidates from files, review and approve, then create anonymized versions." and the 5-tab bar visible]*

The page has **five tabs** across the top:

| Tab | Badge | Purpose |
|---|---|---|
| **Pending Approval** | Amber with count | Review candidate names waiting for a decision |
| **Approved** | Green with count | Names that WILL be redacted when anonymization runs |
| **Do Not Redact** | None | Names that will NEVER be redacted (exceptions) |
| **Extract Names** | None | Pull candidate names out of your files |
| **Actions** | None | Run anonymization and perform cleanup |

---

## The Anonymization Workflow (Big Picture)

The end-to-end flow has three phases, shown as a visual indicator inside the **Extract Names** tab:

```mermaid
flowchart LR
    A["1. Select Files"] --> B["2. Review Names"]
    B --> C["3. Anonymize"]
    style A fill:#bbdefb
    style B fill:#bbdefb
    style C fill:#bbdefb
```

> 🖼️ *[Screenshot placeholder: The three-phase pill indicator showing "1. Select Files", "2. Review Names", "3. Anonymize" with current phase highlighted in blue]*

You can follow the guided flow in the **Extract Names** tab, or work directly in individual tabs for each step.

---

## Step-by-Step: The Guided Flow

### Phase 1 — Extract candidate names from your files

Go to the **Extract Names** tab.

> 🖼️ *[Screenshot placeholder: Extract Names tab showing Step 1 — file selection list with checkboxes, search box, "Select All" link, and "Extract Names from X file(s)" button at the bottom]*

#### Step 1.1 — Pick files

You'll see:
- A **search box** at the top ("Search files...")
- **"Select All"** and **"Deselect All"** links
- A scrollable list of your files, each with:
  - Checkbox
  - Filename
  - Type badge (PDF=red, DOCX=blue, XLSX=green, etc.)
  - File size
  - An **"extracted"** badge (green) if candidates have already been pulled from this file

Check the files you want to extract names from.

#### Step 1.2 — (Optional) Re-extract

Below the file list, a **"Re-extract (include already approved names)"** checkbox lets you run extraction again on files you've already processed. Useful if:
- You want to pick up names the AI missed on first pass
- You've changed the detection model (e.g., enabled LLM extraction)

#### Step 1.3 — Start extraction

Click **"Extract Names from X file(s)"** (blue button, disabled until at least one file is selected).

> 🖼️ *[Screenshot placeholder: Progress bar in Step 1 showing "Processing file 3/10: client_SOW_2024.pdf... (47 candidates so far)"]*

A progress bar appears showing:
- Current file being processed
- Running total of candidates found
- File-by-file progress

The system uses:
- **SpaCy NER** (built-in) to detect people, organizations, and other entity types
- **LLM extraction** (optional, if enabled in config) to catch names that SpaCy misses — see [Anonymization Configuration](../configuration_and_settings/anonymization_configuration.md)

### Phase 2 — Review and approve candidates

When extraction completes, the panel shifts to **Step 2 — Review Discovered Names**.

> 🖼️ *[Screenshot placeholder: Step 2 showing grouped candidates by entity type with expanded ORG group containing several client names, checkboxes, and "DNR" / "Delete" buttons]*

Candidates are **grouped by entity type**:

| Type | Badge color | Examples |
|---|---|---|
| **ORG** | Purple | Company names, firm names |
| **PERSON** | Blue | People's names |
| **EMAIL** | Teal | Email addresses |
| **PHONE** | Orange | Phone numbers |
| **DATE** | Pink | Specific dates |
| **ADDRESS** | Indigo | Street addresses |
| **MONEY** | Green | Dollar amounts |
| **PERCENTAGE** | Yellow | Percent values |
| **OTHER** | Gray | Anything else |

Click a group header to expand it and see all candidates in that type. Each candidate row shows:
- Checkbox
- The name itself
- A dropdown to **change its entity type** if the AI got it wrong (e.g., "Washington" detected as PERSON should be OTHER)
- Source (extracted or manually added)
- Count of files containing the name
- **"DNR"** button — move to the Do Not Redact list
- **"Delete"** button — remove from candidates entirely

#### Your decision on each candidate

For each name, decide:

| Decision | Click | What it does |
|---|---|---|
| **Redact this** | Checkbox → "Approve Selected" | Adds to approved list — will be replaced with `[ENTITY_xxx]` during anonymization |
| **Never redact this** | "DNR" button | Adds to Do Not Redact list — always preserved |
| **Ignore this** | "Delete" button | Removes from candidates — no action will be taken on it |

**Bulk selection**: check a group's header to select all candidates in that type. Or select individual checkboxes across groups.

**Bulk actions bar** (appears when anything is selected, blue background):
- **"Approve"** — approve all selected
- **"Move to DNR"** — move all selected to DNR
- **"Delete"** — remove all selected from candidates

### Phase 3 — Run anonymization

Once you've approved the names you want redacted, you can run anonymization.

**Two ways to get here:**
- From the **Extract Names** tab, the workflow moves to Step 3 automatically when candidates are reviewed
- From the **Actions** tab, at any time

#### In the Actions tab

> 🖼️ *[Screenshot placeholder: Actions tab showing the 4-card status overview (Pending, Approved, DNR, Current Version), then the Run Anonymization section with version label input and file list]*

The top of the Actions tab shows a **status overview** with four cards:

| Card | Shows |
|---|---|
| **Pending Review** | Count of candidates still awaiting a decision |
| **Approved** | Count of names that will be redacted |
| **Do Not Redact** | Count of protected names |
| **Current Version** | Latest anonymization version run (e.g., "v1.0") |

Below that, the **Run Anonymization** section:

1. **Version Label** input — optional; examples: `v1.0`, `batch_march_2026`. Auto-generated if left empty. Useful for tracking which approved-name list was used for a given run.

2. **Select Documents** — choose which files to anonymize:
   - **Leave empty** to anonymize all documents
   - Or use the search box, Select All / Deselect All, and checkboxes to pick specific files
   - Each file shows its current anonymization version badge, or "not anon" if not yet processed

3. Click **"Run Anonymization on X file(s)"** (or "Run Anonymization on All Files" if nothing is selected).

> ⚠️ **Precondition**: You cannot run anonymization if there are **zero approved names**. The button is disabled, and an amber warning appears: *"No approved names. Approve names in the Pending Approval tab first."*

#### Watching it run

> 🖼️ *[Screenshot placeholder: Progress bar during anonymization showing "Anonymizing file 5/12: legal_contract.pdf... (4 done)"]*

A progress bar shows:
- Current file being anonymized
- Completed count
- Running state updates every few seconds

When done, a green summary appears:
> **"Anonymization complete (version: v1.0) | Processed: X | Skipped: Y | Failed: Z"**

In the **Extract Names** flow view, Step 3 shows a result card with:
- A blue banner: **"Anonymization Complete"**
- Big stat numbers: processed (green), skipped (yellow), failed (red)
- Version label
- **"Start New Pipeline"** button to reset and begin again

---

## Step-by-Step: Working Tab-by-Tab

If you prefer to manage lists directly without the guided flow, here's what each tab does.

### Tab: Pending Approval

Names waiting for your decision.

> 🖼️ *[Screenshot placeholder: Pending Approval tab showing "Add a name to review..." input, bulk action bar, and grouped candidate list]*

**To add a name manually:**
1. Type into the **"Add a name to review..."** input
2. Press Enter or click **"Add"**

**To act on existing pending names:**
- Expand entity-type groups
- Check names and use bulk actions: **Approve**, **Move to DNR**, or **Delete**
- Change an entity type via the per-row dropdown if miscategorized

### Tab: Approved

Names confirmed to be redacted when anonymization runs.

> 🖼️ *[Screenshot placeholder: Approved tab grouped by entity type, showing rows with "DNR" and "Remove" buttons]*

Each row has:
- The name
- Source (extracted / manual)
- **"DNR"** button — move to Do Not Redact
- **"Remove"** button — remove from approved (will not be redacted)

> 💡 This list is the **source of truth** for anonymization. Only names here are redacted. Carefully review before running.

### Tab: Do Not Redact

Names that will **never** be redacted, even if the AI flags them.

> 🖼️ *[Screenshot placeholder: Do Not Redact tab with "Name to protect..." input and "Reason (optional)" input, plus list of protected names]*

**To add a name:**
1. Type into **"Name to protect..."**
2. Optionally add a **"Reason"** (e.g., *"geographic name"*, *"common term"*)
3. Press Enter or click **"Add"**

Good candidates for this list:
- Place names mistaken for people (e.g., "Washington", "Jordan")
- Product/technology names (e.g., "Salesforce", "Filevine")
- Common titles (e.g., "Director", "Partner")
- Words you *want* to keep in anonymized output

### Tab: Actions

Shown earlier — this is where you run anonymization or clean up.

### The cleanup option (destructive)

At the bottom of the **Actions** tab, there's a red-bordered **"Cleanup Anonymization Data"** section:

> 🖼️ *[Screenshot placeholder: Cleanup section with red border, description of what it deletes, and "Cleanup..." button]*

Clicking **"Cleanup..."** opens a confirmation modal showing exactly what will be deleted:

- All anonymized chunks from the search index
- All anonymized blobs from storage
- All anonymization metadata on files
- All names in the redact list
- All names in the DNR list

Marked in bold red: **"This cannot be undone."**

> ⚠️ Only use this if you want to **completely reset** anonymization — for example, after a major policy change, or before a fresh batch with new rules. There is no "undo" button.

Confirm by clicking **"Confirm Cleanup"** (red). A result card shows counts for each thing cleared.

---

## Deep Dive: What "Anonymization" Actually Produces

### The dual-library model

Running anonymization doesn't overwrite your original documents — it **creates a second, parallel library**:

```mermaid
flowchart LR
    A["Original document<br/>(stays intact)"] --> B["Original chunks<br/>in search index"]
    A --> C["Anonymized copy<br/>created"]
    C --> D["Names replaced with<br/>[ENTITY_001], [EMAIL_002], ..."]
    D --> E["Anonymized chunks<br/>in parallel index"]
    E --> F["Available for<br/>Anonymized-mode chat"]
```

- **Original library**: untouched. Full Access chat mode uses this.
- **Anonymized library**: redacted chunks + placeholder identifiers. Anonymized chat mode uses this.

Both are stored; no data is destroyed unless you run Cleanup.

### The three name lists working together

```mermaid
flowchart TD
    A["New document being<br/>anonymized"] --> B["For each detected name..."]
    B --> C{"Is the name in<br/>the DNR list?"}
    C -->|"Yes"| D["Preserve unchanged"]
    C -->|"No"| E{"Is the name in<br/>the Approved list?"}
    E -->|"Yes"| F["Replace with<br/>[ENTITY_xxx]"]
    E -->|"No"| G["Skip — not redacted<br/>(requires approval)"]
    D --> H["Continue to<br/>next name"]
    F --> H
    G --> H
```

- **Approved** = "redact this"
- **Do Not Redact** = "never redact, even if detected"
- **Pending** = "I haven't decided yet" — not used in anonymization

### Placeholder mapping and reversal

When a name is redacted to `[ENTITY_001]`, the original → placeholder mapping is stored in an Azure Table Storage table. This means:

- Placeholders are **stable** — the same real name always becomes the same placeholder
- A reverse lookup is possible for audit purposes
- If you run anonymization again, existing mappings are reused so placeholders don't change unnecessarily

### How anonymized chat behaves

When you toggle **Anonymized** mode in Chat:

- The Assistant searches only the anonymized index
- The system prompt tells it: *"Never mention placeholder IDs like `[ENTITY_001]` — translate them into natural language like 'a client'"*
- PDF view links are hidden (source documents would reveal identity)
- The Assistant is instructed to speak as *"Sikich sharing expertise"* — "We've done several Filevine implementations..." instead of naming a specific client

Example contrast:

| Mode | Answer style |
|---|---|
| **Full Access** | "In the ACME engagement documented in **ACME_SOW_2024.pdf**, we billed $450/hr for senior consultants." |
| **Anonymized** | "In a past engagement, we billed $450/hr for senior consultants. This rate is consistent across our Filevine implementation work." |

For more on the prompt rules, see [Agent Prompt Customization — ANONYMIZED_MODE_RULES](../configuration_and_settings/prompt_customization.md).

---

## Deep Dive: Detection Behind the Scenes

### Two detectors, one list

The system combines two approaches to find candidate names:

1. **SpaCy Named Entity Recognition (NER)** — a pretrained language model that identifies PERSON, ORG, GPE (location), DATE, MONEY, and PERCENT entities. Fast, local, no cost per document.

2. **LLM extraction** (optional) — the Assistant's smart model can also scan documents for names. Slower and costs tokens per document, but catches entities SpaCy misses (e.g., context-dependent names, unusual formats).

Enabled via `ANONYMIZATION_LLM_EXTRACTION_ENABLED` — see [Anonymization Configuration](../configuration_and_settings/anonymization_configuration.md).

### Why human review is required

The detectors over-flag *and* under-flag:

- **Over-flagging**: "Washington" (place) detected as PERSON, "Apple" (company) detected as ORG even when it means the fruit
- **Under-flagging**: unusual name formats, titles-as-names ("Dr. Chen"), hyphenated names

That's why **nothing gets redacted without your explicit approval**. The candidates are just suggestions.

### Re-extraction strategy

As you work:
- Re-extract after a new batch of uploads
- Re-extract after you change detection settings (e.g., enabling LLM extraction)
- Re-extract after you've approved many names, to see what's still un-reviewed

The **"Re-extract (include already approved names)"** checkbox controls whether already-approved names show up as candidates again (useful for sanity checks).

### Versioning

Every anonymization run has a **version label** (`v1.0`, `v2.0`, etc.). The version is stored in the file's metadata.

This lets you:
- Know when a file was last anonymized
- Re-anonymize after your approved list grows
- Maintain an audit trail

When a new version is run on a file that's already been anonymized, the old anonymized chunks are replaced with the new ones.

---

## Common Workflows

### First-time setup

1. Upload a representative sample of your documents (20–50 files)
2. Go to **Extract Names** tab
3. Select all files and run extraction
4. Review candidates — approve client names, move place names / products / technologies to DNR
5. Run anonymization with label `v1.0`
6. Test in Chat (switch to Anonymized mode)

### Adding new documents

After uploading new files:

1. Go to **Extract Names**
2. Select only the new files (the "extracted" badge shows which have been processed)
3. Run extraction
4. Review and approve new candidates
5. Re-run anonymization — files update to the new version

### Periodic maintenance

Monthly or quarterly:

1. Review **Pending Approval** — is anything still waiting?
2. Review **Approved** — are any names there by mistake? Remove if so.
3. Review **Do Not Redact** — still accurate? Any overly-broad entries?
4. Re-extract on documents that failed OCR or had enrichment upgraded

### Major policy change

If your redaction policy changes significantly (e.g., new compliance rules requiring more fields to be redacted):

1. Go to **Actions → Cleanup Anonymization Data**
2. Confirm the cleanup (destructive!)
3. Rebuild from scratch: Extract → Review → Anonymize with new rules
4. Label the new version distinctively (e.g., `v2_new_policy`)

---

## Why This Matters

### The business case

Anonymization unlocks use cases that would otherwise be impossible:

| Without anonymization | With anonymization |
|---|---|
| Can't share past work with prospects | Share aggregate experience: *"We've done 7 Filevine migrations across legal firms"* |
| Internal-only knowledge | Safe externally-facing knowledge base |
| Every case study requires manual scrubbing | Automated, consistent redaction with audit trail |
| Knowledge locked to account teams | Cross-team knowledge sharing without breaching confidentiality |
| Training materials require separate anonymized copies | One library serves both cases via the mode toggle |

### The compliance angle

Anonymization supports:
- **Client confidentiality agreements** — share insights, not identities
- **Regulatory requirements** — data minimization where possible
- **Internal sharing** — teams can learn from each other's work without cross-exposure
- **External case studies** — blog posts, sales pitches, conference talks without client approval overhead

### The audit trail

Every run is recorded:
- **Version label** ties each anonymized chunk to a specific policy snapshot
- **Mapping table** supports reverse-lookup when authorized
- **Named approved/DNR lists** document what the policy was at each point in time

---

## What Can Go Wrong

| Issue | What you'll see | What to do |
|---|---|---|
| **Anonymization button disabled** | Amber warning: *"No approved names..."* | Go to Pending Approval or Extract Names, review candidates, and approve at least one name |
| **Missed names in anonymized output** | Real client names still visible in anonymized Chat mode | (a) Add the name to the Approved list, (b) Re-run anonymization on affected files. Consider enabling LLM extraction for better recall |
| **Over-redaction** | Common words / places replaced with placeholders | Add those words to the Do Not Redact list. Re-run anonymization |
| **"Washington" detected as PERSON** | Place names grouped under PERSON | Change the entity type via the per-row dropdown, or move to DNR |
| **Extraction is slow** | Progress bar crawls for large batches | Normal for big batches. LLM extraction roughly doubles the time. Run overnight if needed |
| **Anonymization run fails partway** | "Failed" count > 0 | Check the error; often a corrupted or locked file. Re-upload and retry |
| **Wrong version label used** | Version shows something unexpected | Re-run anonymization with the correct label. The system replaces the old chunks |
| **Accidentally clicked Cleanup** | All anonymization data gone | No undo. Rebuild: extract → review → anonymize. Consider renaming the Cleanup button or adding permission controls |
| **Anonymized chat returns results but they mention real names** | Placeholder text like "For ACME Corp..." appears | The source document chunk wasn't properly redacted. Re-run anonymization on that specific file |
| **PDF link still appears in anonymized mode** | Clicking the link opens the original PDF | Bug: the UI should hide these. Report to admin — it's an implementation issue, not a data issue |

### Tips for a clean anonymized library

- **Review DNR generously** — over-redaction is as bad as under-redaction for usability
- **Use clear version labels** — `v1_initial`, `v2_expanded_redaction`, not just `v1` and `v2`
- **Re-run periodically** — as new files are added and lists grow, chunks need updating
- **Test the result** — after each major run, ask questions in anonymized Chat mode and verify no real names appear
- **Document your policy** — keep a separate note of what each version means (which names were added/removed between versions)

---

## Related

- [Anonymization Configuration](../configuration_and_settings/anonymization_configuration.md) — environment variables, SpaCy vs LLM detection, name-table storage
- [Chat](ai_question_answering.md) — using Anonymized mode
- [Agent Prompt Customization](../configuration_and_settings/prompt_customization.md) — editing `ANONYMIZED_MODE_RULES`
- [Document Upload](document_upload.md) — getting files into the system before extraction
- [Knowledge Graph](knowledge_graph.md) — the anonymized graph used in anonymized chat
