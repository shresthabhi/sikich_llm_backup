# Chatting with the Assistant

Ask natural-language questions about your uploaded documents and get answers with citations.

---

## Business Value at a Glance
- **Ask in plain English.** Users do not need to know how to phrase a query — they ask questions the way they would ask a colleague.
- **Every answer is cited.** Each answer points back to the exact documents and sections it came from, so users can verify before acting.
- **Saves hours of reading.** Instead of opening 5 long documents to find one fact, users get the fact and the reference in seconds.
- **Same-question, same-answer reliability.** The system gives consistent answers, so two team members get the same result from the same library.
- **Knowledge is always available.** New hires, traveling consultants, and after-hours users all have the same access to the firm's institutional knowledge.

---

## Where to Chat

Navigate to the **Chat** page (`/chat`) from the main menu.

> 🖼️ *[Screenshot placeholder: Empty chat page showing the Sikich logo, "Welcome to Sikich Compass" heading, "Ask a question about your documents to get started" description, and the input box at the bottom]*

The page has three zones:
- **Top bar** — mode toggles and conversation controls
- **Message area** — where the conversation appears
- **Input box** — where you type your question (bottom of the page)

---

## Chat Modes: Simple vs. Agent

Before asking a question, pick the right mode for what you need.

### The Agent toggle (top right)

Two modes are controlled by the **Agent toggle** button:

| Toggle State | Mode | When to use |
|---|---|---|
| **"Simple RAG"** (gray, search icon) | Simple Q&A | Quick factual questions, direct lookups |
| **"Agent"** (blue, robot icon) | Agent Mode | Complex questions, comparisons, multi-step reasoning, document generation |

> 🖼️ *[Screenshot placeholder: Top bar showing the Agent toggle in both states — "Simple RAG" gray and "Agent" blue]*

Click the toggle to switch between them. Your choice applies to all questions in the current conversation until you switch again.

### Simple RAG mode (fast and direct)

- The Assistant searches your documents and writes an answer directly
- **One search, one answer** — no multi-step planning
- Typical response time: **2–5 seconds** to start, streams to completion in seconds
- **Best for**: "What's the payment term in the ACME SOW?", "When did we start working with Client X?", "Summarize the Q1 report"

### Agent mode (thorough and multi-step)

- The Assistant breaks complex questions into sub-steps
- It can do up to **5 tool calls per question** — searching multiple angles, extracting structure, comparing documents, querying the knowledge graph
- Typical response time: **5–30 seconds** depending on complexity
- **Best for**: "Compare the billing rates across all our Litify engagements", "Create an SOW like the last one but for ACME", "What technologies have we used across all projects?"

---

## Anonymized Mode (top right, next to Agent toggle)

A second toggle controls whether the Assistant can reveal client identities.

| Toggle State | Mode | What changes |
|---|---|---|
| **"Full Access"** (gray, unlocked) | Normal | All information available; "View PDF" links work; client names shown |
| **"Anonymized"** (amber, locked) | Anonymized | Client names are never mentioned; the Assistant speaks as "Sikich sharing expertise"; PDF links hidden; only the anonymized knowledge graph is used |

> 🖼️ *[Screenshot placeholder: Top bar showing Anonymized toggle in both states — "Full Access" unlocked and "Anonymized" locked in amber]*

Use Anonymized mode when:
- Discussing work with clients or prospects who shouldn't see other clients' details
- Sharing insights externally
- Training materials or case-study content

See [Anonymization](anonymization.md) for how the anonymized knowledge base is built.

---

## How to Ask a Question

### Step 1 — Pick your mode

Use the **Agent** and **Anonymized** toggles in the top bar before typing.

### Step 2 — Type your question

Click into the input box at the bottom. The placeholder reads:
> *"Ask a question about your documents..."*

Type in natural language. Some examples:
- *"What's the total value of the Q1 SOWs?"*
- *"List every engagement we've done with Litify"*
- *"Compare the deliverables in SOW 075328 and SOW 082301"*

> 🖼️ *[Screenshot placeholder: Chat input box with a typed question and the blue send button (paper plane icon) highlighted]*

### Step 3 — Submit

Three ways:
- Press **Enter**
- Click the **blue paper plane (send) button** on the right of the input
- (To add a newline instead of sending, press **Shift + Enter**)

### Step 4 — Watch the answer stream in

Your question appears right-aligned in blue. The Assistant's response appears left-aligned in white.

The response **streams word by word** as it's generated — you can start reading before it finishes.

---

## What You See During an Answer

### In Simple mode

The answer streams as a single block of markdown text. Below the answer, a **SOURCES** section shows which documents were used.

> 🖼️ *[Screenshot placeholder: Simple mode response with markdown-formatted text and a "SOURCES" header followed by 3 source cards]*

### In Agent mode — the "thinking" display

The Assistant shows you its reasoning in real time as a collapsible section at the top of the response.

> 🖼️ *[Screenshot placeholder: Agent mode response showing the collapsible "Working... (4 steps)" section with a blue pulsing indicator, multiple step rows with badges, and markdown content streaming below]*

While it's thinking, you see:
> **"Working... (X steps)"** with a pulsing blue indicator

Each step appears as it happens, with a colored badge showing what type:

| Badge color | Step type | Meaning |
|---|---|---|
| **Purple** | Classification | Picking a strategy based on query type |
| **Blue** | Tool Call | Running a specific tool (search, comparison, etc.) |
| **Green** | Tool Result | What that tool returned, with execution time |
| **Amber** | Thinking | Reasoning between steps |
| **Red** | Error | Something went wrong in a step |

Click any step to expand details (arguments passed to a tool, the raw result, reasoning text).

When done, the indicator changes to **"Completed in X steps"**.

### The sources panel

Below the answer text, every cited document appears as a source card.

> 🖼️ *[Screenshot placeholder: Source card collapsed showing filename and page, and the same card expanded showing a snippet with query terms highlighted in yellow and a "View PDF" link]*

Each card shows:
- **Filename** (bold) with page number if relevant (e.g., "ACME_SOW_2024.pdf p. 3")
- **Chevron icon** — click to expand

When expanded:
- The **text snippet** that supports the answer, with your query terms **highlighted in yellow**
- A **"View PDF"** link (blue, external-link icon) to open the source document in a new tab
  - In Anonymized mode, this link is hidden

---

## Controlling the Conversation

### New chat (clear everything)

Click **"New chat"** (top right, plus icon). The message list clears completely, and any in-progress response is cancelled.

Use this to start a fresh topic without the Assistant trying to connect back to the old conversation.

> 🖼️ *[Screenshot placeholder: Top bar showing "New chat" and "Copy conversation" buttons]*

### Copy the conversation

Click **"Copy conversation"** (top right, copy icon). The full conversation (your questions + the Assistant's answers) is copied to your clipboard. The button briefly shows **"Copied!"** to confirm.

### Copy a single answer

Below any completed assistant message, a small **"Copy"** button appears. It copies just that one answer.

### Cancel mid-stream

If the Assistant is taking too long, or you realize your question was wrong:
- **Press ESC** while the response is streaming
- The stream stops immediately; whatever was generated so far stays visible in the chat

The placeholder text in the input box changes to *"Press ESC to cancel..."* while loading, as a reminder.

---

## Deep Dive: Agent Mode — What's Actually Happening

Agent mode runs a multi-step plan on your question. Here's what happens under the hood.

```mermaid
flowchart TD
    A["Your question"] --> B["Classify query<br/>(Search? Compare? Generate?<br/>Graph? Collection?)"]
    B --> C["State a plan<br/>(you see: 'Plan: I will...')"]
    C --> D["Execute tools<br/>(up to 5 tool calls)"]
    D --> E{"Enough info<br/>to answer?"}
    E -->|"No"| F["Run another<br/>tool call"]
    F --> E
    E -->|"Yes"| G["Synthesize answer<br/>with citations"]
    G --> H["Stream answer<br/>to your screen"]
```

### The 14 tools the Agent can use

The Agent picks from a toolbox of 14 capabilities based on your question:

| Tool | When it's called |
|---|---|
| **Search documents** | Any content question — "find mentions of X", "what does the SOW say about Y?" |
| **List files** | "What files do I have?", "show me all SOWs" |
| **Get file info** | When a specific document is referenced |
| **Compare documents** | "Compare X and Y", "which engagement had a higher rate?" |
| **Summarize document** | "Give me a full summary of X" (uses LLM, slow) |
| **Get precomputed summary** | "What is X about?" (fast, reads cached summary) |
| **List templates** | Document generation — find available templates |
| **Generate document** | Create a new DOCX from a template |
| **Extract SOW variables** | Pull defaults from a reference document ("like the last one") |
| **Extract document structure** | Get the section outline of a document |
| **Run graph query** | Entity/relationship questions ("what clients do we have?") |
| **Get client overview** | "Show me everything for ACME" |
| **Find similar projects** | "Which projects used Salesforce?" |
| **Get collection insights** | "What's in our library?", "what topics are we missing?" |

### The Agent's reasoning style

The Assistant is trained to:

1. **Start with a plan** — "Plan: I will first search for X, then compare Y, then synthesize." (skipped for trivial queries)
2. **Search broadly first** — for coverage questions, do 2–3 searches with different angles
3. **Cite every claim** — "According to **ACME_SOW_2024.pdf** (p. 3)..."
4. **Admit gaps** — if something isn't in your documents, it says so explicitly rather than making something up
5. **Maintain context** — if you say "tell me more about that project," the Agent remembers which project you meant

### Coverage queries

For "list all X" or "what have we done with Y" questions, the Agent automatically:
- Runs multiple searches with different phrasings
- Uses an exhaustive search mode that returns more candidates
- Reports explicitly: *"Based on N document chunks found across M searches..."*
- Flags incomplete coverage: *"There may be additional documents not captured in this search."*

This is controlled by the Agent's prompt rules — see [Agent Prompt Customization](../configuration_and_settings/prompt_customization.md) for tuning.

---

## Deep Dive: How Simple RAG Finds Your Answer

Even "Simple" mode is doing several things in parallel:

```mermaid
flowchart LR
    A["Your question"] --> B{"Query rewriting<br/>(generate variants)"}
    B --> C["Variant 1:<br/>original question"]
    B --> D["Variant 2:<br/>rephrased"]
    B --> E["Variant 3:<br/>different angle"]
    C --> F["Hybrid search<br/>(meaning + keywords)"]
    D --> F
    E --> F
    F --> G["Top 10 chunks<br/>retrieved"]
    G --> H{"Reranking<br/>enabled?"}
    H -->|"Yes"| I["Cohere/LLM<br/>reranks"]
    H -->|"No"| J["Skip"]
    I --> K["Best chunks<br/>sent to LLM"]
    J --> K
    K --> L["LLM writes answer<br/>from chunks"]
    L --> M["Answer streamed<br/>to your screen"]
```

Key ideas:

- **Semantic + keyword search together** — catches both "find the document that says $450/hr" (keyword) and "show me the engagement with the highest rate" (semantic)
- **Query rewriting** — the system generates 3 variants of your question so phrasing differences don't cause you to miss relevant documents
- **Citations come from retrieval** — the chunks that were retrieved become the source cards you see

For tuning this behavior, see [Retrieval & Search Tuning](../configuration_and_settings/retrieval_tuning.md).

---

## Example Conversations

### Example 1 — Simple factual question

**You**: "What's the SOW number for the Litify staff augmentation engagement?"

**Assistant** (Simple mode, ~2 seconds): "According to **Client 2 - Litify Sikich Staff Aug SOW 075328 v3.pdf**, the SOW number is **075328**."

Sources: 1 document cited.

### Example 2 — Comparison (Agent mode)

**You**: "Compare the hourly rates between the two Filevine SOWs."

**Assistant** (Agent mode):
- **Plan**: I will find all Filevine SOWs, then compare the billing rate sections.
- **Step 1** (Tool call): `list_files(tags=['Filevine'])` → 2 files found
- **Step 2** (Tool call): `compare_documents(filenames=[...], query='hourly rates')` → rate tables extracted
- **Final answer**: A markdown table comparing the two rate structures with citations.

~12 seconds. 3 source cards.

### Example 3 — Document generation trigger

**You**: "Create an SOW like the Litify one but for ACME Corp and only 50 hours of consulting."

**Assistant** (Agent mode):
- **Plan**: I will extract the structure and variables from the Litify SOW, then generate a new one with your changes.
- **Step 1**: `extract_document_structure` on the Litify SOW → section outline
- **Step 2**: `extract_sow_variables` → defaults (client, services, rates)
- **Step 3**: asks you conversationally: *"I have everything from the Litify SOW. For ACME, I just need their contact info and confirmation to change the consulting hours from 60 to 50. Anything else?"*
- **Step 4** (after you reply): `generate_document` → new DOCX created
- **Final answer**: Download link for the generated SOW.

See [Document Generation](document_generation.md) for the full workflow.

---

## Why This Matters

Natural-language search changes how teams work with their documents.

### The time savings

| Traditional approach | With the Assistant |
|---|---|
| Grep through shared drives | Ask in plain English |
| Open 10 PDFs to find one rate | Get the rate + citation in 3 seconds |
| "Was there a similar clause in the 2023 SOW?" → manual review | Instant answer with the exact chunk quoted |
| Comparing two contracts side-by-side in separate windows | Structured comparison delivered as markdown |
| New team member spending a week reading old engagements | Key facts queryable on day one |

### The trust difference

Because **every answer includes citations**, you can:
- **Verify before acting** — click through to see the source PDF
- **Catch AI mistakes** — if a citation doesn't support the claim, you'll see it
- **Attribute knowledge correctly** — know which document a fact came from

### When Agent mode pays for itself

Agent mode is slower and costs more per query, but it's the difference between:
- *"Here's the rate in the Litify SOW"* (Simple) — **one answer**
- *"Here are the rates across all 7 engagements we've done with Filevine and Litify clients, with an average of $X and a breakdown by role"* (Agent) — **a synthesis you'd spend an hour assembling manually**

Reach for Agent mode when the value of the synthesis is higher than the 20-second wait.

---

## What Can Go Wrong

| Issue | What you'll see | What to do |
|---|---|---|
| **Irrelevant answer** | Answer references the wrong documents | Rephrase the question. Be more specific about scope ("for ACME" or "in 2024") |
| **Assistant says it can't find something you know exists** | *"I couldn't find this in your documents..."* | (a) Try different phrasing — query rewriting only goes so far, (b) verify the document was uploaded and indexed successfully, (c) check it's tagged properly |
| **Hallucinations (fabricated facts)** | Plausible-sounding claim with no citation, or a citation that doesn't support the claim | Always check citations for important decisions. The Assistant is trained to cite every claim; missing citations are a red flag |
| **Agent hits tool-call limit** | *"I've reached the maximum number of tool calls for this query. Here's what I found so far..."* | Ask a narrower follow-up question. Or raise `MAX_TOOL_CALLS` in `.env` — see [Environment Variables](../configuration_and_settings/environment_variables.md) |
| **Slow responses** | Agent mode taking 30+ seconds | Normal for complex queries. Press ESC to cancel and rephrase more simply if needed |
| **Stream cancelled unexpectedly** | Partial answer, no completion | Usually a network hiccup. Ask the question again |
| **"View PDF" link 404s** | Source link opens to an error page | The file was deleted after being indexed. Re-upload the source document |
| **Answers differ between runs** | Same question, different wording of answer | Normal — LLMs introduce slight variation even at low temperature. The **facts** should be stable; the **phrasing** won't be |
| **Agent keeps asking for clarification** | *"Which client are you referring to?"* | The Assistant lost conversation context. Start a new chat, or include the client name in your next message |
| **Sources are anonymized placeholders** | Source cards show `anon_doc_001.pdf` | You're in Anonymized mode. Toggle to "Full Access" to see real filenames |

### Tips for better answers

- **Be specific** — "What was the total value of the Q1 2024 Litify SOW?" beats "How much money?"
- **Name things explicitly** — the Assistant remembers context, but only within the current conversation
- **Use Agent mode for synthesis** — "compare," "list all," "across all projects"
- **Use Simple mode for facts** — "what is X", "who is Y", "when did Z"
- **Click sources** — trust but verify. Citations are there for a reason

---

## Related

- [AI Agent Mode](ai_agent_mode.md) — deeper dive into the Agent's tool system
- [Advanced Search](advanced_search.md) — retrieval internals
- [Document Generation](document_generation.md) — generating documents from chat
- [Anonymization](anonymization.md) — how the anonymized knowledge base is built
- [Knowledge Graph](knowledge_graph.md) — how entity relationships power the Agent
- [Agent Prompt Customization](../configuration_and_settings/prompt_customization.md) — tuning the Assistant's behavior
- [Retrieval & Search Tuning](../configuration_and_settings/retrieval_tuning.md) — improving search quality
