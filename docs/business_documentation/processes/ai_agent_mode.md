# AI Agent Mode

## TL;DR
AI Agent Mode transforms the Sikich Assistant from a simple Q&A system into a proactive problem-solver. It allows the AI to understand complex requests, formulate multi-step plans, and utilize a suite of up to 14 specialized tools to gather, analyze, and synthesize information from your documents, providing more comprehensive and insightful answers.

## Business Value at a Glance
- **Handles complex questions, not just simple lookups.** Things like "compare these three SOWs" or "find every project that used Salesforce" get done in one step.
- **Replaces work that used to take hours.** The agent searches, compares, summarizes, and pulls relationships across documents — all without manual effort.
- **Transparent reasoning.** Users can see what the agent did and which documents it used, so they can trust and verify the answer.
- **Scales expertise.** A junior consultant gets answers as thorough as a senior consultant would have produced — the agent knows which tools to use.
- **One assistant, many capabilities.** Search, comparison, summary, document generation, and relationship queries all live behind a single chat box.

## Why This Matters
Agent Mode is critical for addressing complex business challenges that require more than a simple lookup. By empowering the AI to perform multi-step reasoning and use various tools, the system can tackle intricate questions, perform detailed analyses, and automate tasks that would otherwise require significant manual effort. This leads to deeper insights, more thorough responses, and ultimately, more valuable assistance for the user.

## What Can Go Wrong
-   **Incorrect Tool Selection:** The AI might choose the wrong tool for a given step, leading to irrelevant or incorrect results.
-   **Flawed Planning:** If the AI's initial plan is logically unsound, the entire sequence of actions might fail to produce a useful answer.
-   **Looping Behavior:** The agent might get stuck in a repetitive loop, constantly trying the same failed approach.
-   **Context Loss:** In long chains of actions, the AI might lose track of the original query's context, leading to drift in its problem-solving.
-   **Slow Execution:** Chaining multiple tools can be time-consuming, potentially leading to longer wait times for the user.
-   **Tool Errors:** If an underlying tool fails or returns unexpected data, the agent's subsequent steps might be compromised.
-   **Over-reliance:** Users might over-rely on the agent for tasks better suited for human judgment, especially where subjective interpretation is required.

## What makes Agent Mode different?

Unlike Simple Q&A, which is primarily focused on direct information retrieval, Agent Mode allows the AI to engage in a more dynamic and intelligent problem-solving process. It's not just finding answers; it's actively working to achieve a goal you've set, often by breaking down that goal into smaller, manageable sub-tasks.

Key differences:

-   **Multi-step Reasoning:** Agent Mode can perform a series of logical steps, rather than a single lookup.
-   **Tool Utilization:** It has access to a variety of specialized tools, enabling it to interact with different parts of the system and perform specific actions.
-   **Dynamic Planning:** The AI can adapt its plan based on the results of each step, much like a human problem-solver would.
-   **Deeper Analysis:** Capable of more profound analysis and synthesis of information by combining results from various tool actions.

## 14 specialized tools, chained up to 5 actions

The AI in Agent Mode has access to a growing library of up to 14 specialized tools. These tools allow it to perform various functions, such as:
-   Searching specific types of documents.
-   Extracting entities from text.
-   Summarizing documents or sections.
-   Querying the knowledge graph for relationships.
-   Generating content based on templates.

The AI can intelligently chain these tools together, performing a sequence of actions to fulfill your request. Typically, it can chain up to 5 actions in a single response cycle, allowing for sophisticated problem-solving without excessive processing time.
*(See: [AI Tools Reference](../capabilities/ai_tools_reference.md) for a list of available tools)*

## Planning and tool classification (AI decides which tools to use before acting)

A crucial aspect of Agent Mode is its ability to plan. Before taking any action, the AI first:

1.  **Analyzes the Query:** It deeply understands your request and identifies the core objective.
2.  **Formulates a Plan:** Based on its understanding, it creates a step-by-step strategy to achieve the objective. This plan outlines which information needs to be gathered, which analyses need to be performed, and what output is expected.
3.  **Classifies Tools:** For each step in its plan, the AI intelligently selects the most appropriate specialized tool(s) from its available set. It considers the capabilities of each tool and how it can contribute to the overall goal.

This planning and tool classification process allows the AI to be highly efficient and effective, as it doesn't randomly try tools but makes deliberate choices based on your request. You can often see this planning process displayed as part of the "thinking process" feature, providing transparency into the AI's reasoning.

## 2-3 example scenarios walked through

### Example 1: "Summarize all client meeting notes from the last quarter and identify any action items related to product development."

1.  **Plan:**
    *   Identify "client meeting notes" and "last quarter" as search criteria.
    *   Search documents using these criteria.
    *   For each relevant document, extract key entities and a summary.
    *   Analyze summaries and extracted entities for "action items related to product development."
    *   Consolidate findings.
2.  **Actions (Simplified):**
    *   **Tool 1 (Document Search):** Finds all meeting notes from the last quarter.
    *   **Tool 2 (Summarization/Entity Extraction):** Processes each meeting note, creating summaries and listing key entities.
    *   **Tool 3 (Analysis/Filtering):** Filters summaries and entities to pinpoint action items tagged with "product development."
3.  **Result:** A concise summary of relevant meeting discussions and a list of specific product development action items, cited from the meeting notes.

### Example 2: "Find all documents discussing 'Azure Data Factory' and 'Microsoft Synapse' and create a brief comparison of their core functionalities based on the findings."

1.  **Plan:**
    *   Search for documents containing both "Azure Data Factory" and "Microsoft Synapse."
    *   For each found document, extract information pertaining to the functionalities of both services.
    *   Synthesize the extracted information into a comparative summary.
2.  **Actions (Simplified):**
    *   **Tool 1 (Document Search):** Retrieves documents mentioning both terms.
    *   **Tool 2 (Information Extraction):** Pulls out descriptions, features, and use cases for each technology from the documents.
    *   **Tool 3 (Content Generation/Comparison):** Compiles the extracted information into a comparative overview.
3.  **Result:** A generated text comparing the core functionalities of Azure Data Factory and Microsoft Synapse, with citations to the source documents.

### Example 3: "List all open contracts with 'Sikich Corp' and flag any that expire within the next 90 days."

1.  **Plan:**
    *   Search for documents classified as "contracts" related to "Sikich Corp."
    *   For each contract, extract the expiration date.
    *   Compare expiration dates to the current date to identify those within 90 days.
    *   Present a list of relevant contracts and their status.
2.  **Actions (Simplified):**
    *   **Tool 1 (Document Search with Filters):** Finds all contracts linked to "Sikich Corp."
    *   **Tool 2 (Data Extraction):** Extracts the "expiration date" field from each contract.
    *   **Tool 3 (Date Calculation/Filtering):** Filters the contracts based on a 90-day expiry window.
    *   **Tool 4 (Report Generation):** Formats the list of contracts with upcoming expirations.
3.  **Result:** A table or list of contracts with Sikich Corp. that are due to expire within the next 90 days, including their names and expiration dates.