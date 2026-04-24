# Uploading Documents

Upload documents so the Assistant can answer questions about them, extract insights, and use them as references for generating new documents.

---

## Business Value at a Glance
- **Files become useful in under a minute.** Upload a contract during a meeting and ask questions about it before the meeting ends.
- **No manual tagging needed.** The system reads the document, summarizes it, identifies key names and dates, and adds it to search — automatically.
- **Even scanned documents work.** Old paper files turned into PDFs become searchable, just like Word documents.
- **No duplicates.** The system spots when the same file is uploaded twice and stops it from cluttering the library.
- **Bulk uploads save time.** Drop a folder of 50 files and walk away — the system handles them all.
- **Consistent quality across users.** Every upload gets the same high-quality processing, regardless of who uploaded it.

---

## Where to Upload

Navigate to the **Files** page (`/files`) from the main menu.

> 🖼️ *[Screenshot placeholder: Files page with "Upload" button highlighted in the top-right corner]*

You'll see:
- The **"Upload"** button (blue, with a plus icon) in the top-right corner
- The list of files already uploaded (if any)
- A **search bar**, **filter controls**, and a **"Show Insights"** toggle above the file list

---

## How to Upload: Step by Step

### Step 1 — Open the upload panel

Click the **"Upload"** button. A drag-and-drop panel appears.

> 🖼️ *[Screenshot placeholder: Upload panel open, showing the dashed drop zone and "Drop files here or browse" text]*

### Step 2 — Select your files

Two ways to add files:

- **Drag and drop** one or more files onto the dashed drop zone, **OR**
- Click **"browse"** to pick files using your file explorer

Selected files appear in a list below the drop zone, each with an **X** button to remove it before uploading.

> 🖼️ *[Screenshot placeholder: Drop zone with 3 files selected, each with a remove button]*

### Step 3 — (Optional) Add tags

Below the file list, there's a **Tag Editor** field with placeholder *"Add tag..."*.

- Type a tag and press **Enter** or **comma** to add it
- Each tag becomes a removable badge
- All uploaded files in this batch get the same tags
- Tags help you filter and group files later — see [File Management](file_management.md)

**Examples of useful tags:**
- Client names: `ACME Corp`, `Client-ABC`
- Project identifiers: `project-2024-migration`
- Document categories: `contract`, `sow`, `reference`

### Step 4 — Click "Upload"

Click the blue **"Upload"** button to start. Files are queued immediately.

---

## What You See During Upload

A progress panel appears showing real-time status for every file.

> 🖼️ *[Screenshot placeholder: Upload Progress Panel with header "Uploading 3 file(s)", progress bar at 40%, and file list showing active/queued/done states]*

### The header
- **"Uploading X file(s)"** while in progress → **"Upload complete"** when finished
- A count (like **"3 / 5"**) on the right
- A horizontal progress bar (blue while active, green when complete)

### Per-file display

Each file shows:

| Icon | Meaning |
|---|---|
| ⟳ (blue spinner) | Currently processing |
| (green) | Done — indexed and ready |
| ○ (gray) | Queued — waiting its turn |
| – (gray) | Skipped (duplicate) |
| ✗ (red) | Failed |

For the file currently being processed, you'll see **step progress pills** that light up one by one:

> 🖼️ *[Screenshot placeholder: Close-up of step pills: Hash → Extract → Storage → Chunk → Summary → Entities → Graph, with the first three checked and "Chunk" in progress]*

The seven steps are:

1. **Hash** — generating a unique fingerprint to detect duplicates
2. **Extract** — pulling text out of the document (including OCR for scans)
3. **Storage** — uploading the file to secure cloud storage
4. **Chunk** — breaking the document into searchable pieces
5. **Summary** — writing a short + long summary
6. **Entities** — identifying people, organizations, dates, locations
7. **Graph** *(optional)* — connecting the document into the knowledge graph

A small preview line shows the output of the last completed step (e.g., *"Extracted 4,521 words"*).

### When uploads finish

The panel shows a summary:

> **"X ready · Y skipped · Z failed"**

Click **"Close"** to dismiss the panel. The file table refreshes with your new files.

---

## Supported File Types

The upload panel accepts these formats:

| Format | Extension | Best for |
|---|---|---|
| **PDF** | `.pdf` | Contracts, reports, scanned documents (OCR supported) |
| **Word** | `.docx` | Proposals, SOWs, memos |
| **Excel** | `.xlsx` | Spreadsheets, financial data, tables |
| **PowerPoint** | `.pptx` | Presentations, decks |
| **Plain text** | `.txt` | Notes, transcripts |
| **CSV** | `.csv` | Data exports, structured lists |

> 🖼️ *[Screenshot placeholder: File type dropdown in FilterBar showing all supported types]*

### Special handling

- **Scanned PDFs**: automatically processed with OCR (no extra step needed)
- **PDFs with tables**: if Document Intelligence is enabled, tables are extracted as structured data (see [Optional Services](../configuration_and_settings/optional_services.md))
- **Large files**: processing may take 1–3 minutes for 100+ page documents

---

## Deep Dive: What Happens Behind the Scenes

```mermaid
flowchart LR
    A["You click Upload"] --> B["Fingerprint created<br/>(Hash)"]
    B --> C{"Already uploaded<br/>before?"}
    C -->|"Yes"| D["Marked as<br/>Duplicate, skipped"]
    C -->|"No"| E["Text extracted<br/>(OCR if scanned)"]
    E --> F["File stored<br/>in cloud storage"]
    F --> G["Text broken into<br/>searchable chunks"]
    G --> H["AI writes<br/>summaries"]
    H --> I["AI identifies<br/>key entities"]
    I --> J["Connected to<br/>knowledge graph"]
    J --> K["Ready to search<br/>and use"]
    D --> K
```

### How duplicate detection works

The system creates a mathematical **fingerprint** of the file's contents. If the exact same fingerprint already exists in your library, the new upload is marked as a **duplicate** and skipped — saving storage and avoiding duplicate search results.

> ⚠️ Note: A duplicate is detected by *file contents*, not filename. Two files named differently but with identical contents will be treated as the same document. Conversely, a slightly edited version of an existing document is treated as new.

### How text is pulled from different file types

| File Type | Method | Speed |
|---|---|---|
| Word (.docx) | Direct extraction from the Word document structure | Fast |
| Excel (.xlsx) | Cell-by-cell reading, preserves sheet structure | Fast |
| PowerPoint (.pptx) | Slide text + speaker notes | Fast |
| Plain text / CSV | Direct read | Instant |
| PDF (typed) | Text-layer extraction | Fast |
| PDF (scanned) | **OCR** — the system "reads" the images and converts them to text | Slower (~5–30 seconds extra) |
| PDF (with tables) | Document Intelligence (if enabled) — preserves table structure | Moderate |

### Smart chunking

Instead of cutting documents into fixed-size pieces, the Assistant respects document structure:

- Headings (H1, H2, H3) are treated as natural break points
- Paragraphs stay intact where possible
- Each chunk contains complete, meaningful ideas

This matters because later, when the Assistant searches for answers, it returns these chunks as citations. Well-bounded chunks → better answers with clearer citations.

Read more in [Smart Chunking](../concepts/smart_chunking.md).

### The enrichment pipeline

Once a document is stored and chunked, four AI enrichment steps run in parallel:

- **Short summary** (2–3 sentences) — for quick scanning in file listings
- **Long summary** (multiple paragraphs) — for understanding without reading the full document
- **Entity extraction** — identifies people, organizations, dates, locations, financial terms
- **Graph population** (optional) — creates relationships between clients, projects, technologies, and documents

See [Enrichment Pipeline](../concepts/enrichment_pipeline.md) for the full breakdown.

### Typical timeline

```mermaid
gantt
    title Upload Timeline (Typical Document)
    dateFormat HH:mm:ss
    axisFormat %S

    Hash check      :h, 00:00:00, 1s
    Extract text    :e, after h, 4s
    Cloud storage   :s, after e, 2s
    Chunk           :c, after s, 3s
    Summary         :sum, after c, 6s
    Entity extract  :ent, after c, 6s
    Graph populate  :g, after ent, 5s
```

- **Fast documents** (text files, small PDFs): ready in 15–30 seconds
- **Typical documents** (10–30 page PDFs/DOCX): 30–60 seconds
- **Large or scanned documents** (100+ pages, heavy OCR): 1–3 minutes

Search is available before all steps finish — the file becomes searchable after **Chunk** completes, even while **Summary** and **Entities** are still running.

---

## Bulk Upload

You can upload many files in one batch:

1. Drag all files into the drop zone at once
2. They all get the same tags
3. The progress panel tracks each individually
4. The Assistant processes several files in parallel — a batch of 20 doesn't take 20× as long as one file

> 🖼️ *[Screenshot placeholder: Progress panel during a bulk upload showing multiple files in different states]*

---

## After Upload: Managing Your Files

Once uploaded, files appear in the main **File Table** with:

| Column | What it shows |
|---|---|
| **Filename** | Name with expand arrow to see enrichment detail |
| **Type** | PDF / DOCX / XLSX / etc. |
| **Category** | Auto-detected document type (SOW, MSA, etc.) shown as a colored badge |
| **Size** | File size |
| **Status** | Indexed / ⏳ Pending / ✗ Failed |
| **Anon** | Anonymization version if this file has been anonymized |
| **Tags** | Editable tags |
| **Uploaded** | Upload date |

> 🖼️ *[Screenshot placeholder: File table showing all columns with a mix of indexed, pending, and failed files]*

### Expanding a row

Click the arrow next to a filename to see:
- Short and long summaries
- Extracted entities (grouped by type: people, organizations, etc.)
- Processing versions (which enrichment steps ran)
- Anonymization stats (if applicable)

### Searching, filtering, and sorting

- **Search bar** — type any text; matches filenames and content (300ms delay after you stop typing)
- **File Type** dropdown — filter by format
- **Status** dropdown — Indexed / Pending / Failed
- **Sort By** — Date uploaded / Filename / File size

### Bulk actions

When you select files using checkboxes, a blue action bar appears at the bottom with:

- **Delete** — removes from cloud storage, search index, and metadata (requires confirmation)
- **Tag** — apply tags to all selected files at once
- **Clear** — deselect

> 🖼️ *[Screenshot placeholder: Bulk actions bar with 5 files selected, Delete and Tag buttons visible]*

For deeper file management details, see [File Management](file_management.md).

---

## Why This Matters

Uploading is the entry point to **everything** the Sikich Assistant does:

- **AI Q&A** — the Assistant can only answer questions about documents you've uploaded
- **Document Generation** — past documents are used as references for new ones ("create an SOW like the last Litify one")
- **Cross-document insights** — the more you upload, the richer the knowledge graph and the better the collection-level analysis
- **Anonymization** — uploaded files become candidates for knowledge sharing without revealing client identity

A clean, well-organized upload process means your team spends time on decisions instead of hunting for information.

### Business impact in practice

| Without good upload hygiene | With good upload hygiene |
|---|---|
| Documents buried on shared drives | Searchable in seconds from one place |
| Inconsistent filenames make finding things hard | Tags and metadata make filtering trivial |
| Duplicates clutter results | Duplicate detection keeps the library clean |
| Scanned PDFs are "invisible" to search | OCR makes every page searchable |
| New team members take weeks to ramp up | Past work is immediately accessible |

---

## What Can Go Wrong

Uploads are designed to be robust, but here's what to watch for:

| Issue | What you'll see | What to do |
|---|---|---|
| **File format not supported** | File rejected at the drop zone | Convert to PDF, DOCX, XLSX, PPTX, TXT, or CSV and retry |
| **Upload fails mid-transfer** | Red "Upload failed" message below the Upload button | Check internet connection; retry the upload |
| **Duplicate detected** | File marked "skipped" in the progress panel | This is usually correct — the file is already indexed. If you need a new version, rename or modify the file before re-uploading |
| **Corrupted file** | Status shows "failed" with hover text explaining the error | Re-export or repair the source file; try again |
| **Scanned document produces garbled text** | File uploads but search results are nonsense | Re-scan at higher resolution (300+ DPI), or enable Document Intelligence for complex layouts |
| **Enrichment step fails** | File is still indexed (searchable), but Summary or Entities are empty | Use [Document Reprocessing](document_reprocessing.md) to retry enrichment |
| **File "stuck" on the same step** | Spinner doesn't advance for several minutes | Very large or unusual documents. Wait — failures eventually surface. If still stuck after 5+ minutes, refresh and check status |
| **All uploads fail** | Backend connection error | IT/admin issue — check backend is running and Azure services are reachable |

### Tips to avoid problems

- **Scan at 300+ DPI** if using paper documents — lower resolution degrades OCR accuracy
- **Prefer digital over scanned** where possible — digital PDFs are faster and more accurate
- **Keep filenames meaningful** — tags help, but clear filenames still help humans
- **Tag at upload time** — it's faster than going back and tagging later
- **Start with a small test batch** — before uploading 500 files, upload 5 and verify the enrichment looks correct

---

## Related

- [File Management](file_management.md) — organizing, searching, tagging, and deleting files
- [Document Reprocessing](document_reprocessing.md) — re-running enrichment on existing files
- [AI Question Answering](ai_question_answering.md) — using uploaded documents via chat
- [Smart Chunking](../concepts/smart_chunking.md) — how documents are broken into searchable pieces
- [OCR and Document Intelligence](../concepts/ocr_and_document_intelligence.md) — how scanned documents are processed
