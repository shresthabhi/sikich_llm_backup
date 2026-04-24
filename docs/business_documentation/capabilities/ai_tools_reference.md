# AI Tools Reference

## TL;DR
The AI Agent Mode in Sikich Assistant leverages a suite of up to 14 specialized tools to perform complex tasks. These tools are categorized by their function (Search, Analysis, Generation, Knowledge Graph) and allow the AI to intelligently gather information, process it, and generate comprehensive responses or actions. Each tool has a specific purpose and is chosen by the AI based on the user's query.

## Why This Matters
The ability of the AI to dynamically select and utilize specialized tools is what makes Agent Mode so powerful. It moves beyond simple pattern matching to genuine problem-solving. This modular approach allows the system to tackle a wide range of complex, multi-step queries, extending the AI's capabilities far beyond what a single language model could achieve. It ensures that the AI can interact with different parts of your document ecosystem to find the best possible information and formulate the most accurate and comprehensive answers.

## What Can Go Wrong
-   **Incorrect Tool Selection:** The AI might misinterpret the user's intent and choose an inappropriate tool, leading to irrelevant or failed responses.
-   **Tool Failure:** An individual tool might encounter an error (e.g., a search index is down, a database query fails), interrupting the agent's workflow.
-   **Inefficient Tool Chaining:** The AI might use too many tools or chain them in a sub-optimal order, leading to slow processing times.
-   **Limited Tool Scope:** If a user's query requires a capability not covered by any available tool, the AI will not be able to fully address the request.
-   **Data Access Issues:** A tool might be unable to access the necessary data due to permissions or configuration errors, causing it to fail.
-   **Misinterpretation of Tool Output:** The AI might incorrectly interpret the results returned by a tool, leading to errors in its subsequent reasoning or final answer.

## All 14 AI tools explained for business users

The AI agent within the Sikich Assistant can dynamically select and utilize a variety of specialized tools to fulfill complex requests. These tools empower the AI to perform specific actions, gather information, and interact with various parts of the system.

Here's a breakdown of the types of tools available to the AI, along with examples:

### Category: Search & Retrieval Tools
These tools are designed to efficiently locate relevant information within the vast document repository.

1.  **Document Search Tool**
    *   **Description:** Finds documents or specific sections (chunks) that are highly relevant to a query.
    *   **When AI uses it:** When a question requires finding specific facts, figures, or contexts directly from stored documents.
    *   **Example Question:** "What were the key takeaways from the Q3 earnings report for 2025?"

2.  **Metadata Filter Tool**
    *   **Description:** Filters documents based on their associated metadata, such as date ranges, authors, document types, or custom tags.
    *   **When AI uses it:** When the user's query specifies criteria related to document properties rather than just content.
    *   **Example Question:** "Show me all contracts with 'Client X' that were signed last year."

3.  **Advanced Semantic Search Tool**
    *   **Description:** Understands the meaning and intent behind a query, finding conceptually similar documents even if exact keywords aren't present.
    *   **When AI uses it:** For nuanced questions where direct keyword matches might be insufficient, or for exploring broader topics.
    *   **Example Question:** "Find documents discussing strategies for improving customer satisfaction."

### Category: Analysis & Extraction Tools
These tools help the AI process and make sense of the information it finds.

4.  **Summarization Tool**
    *   **Description:** Generates concise summaries of lengthy documents or specific sections.
    *   **When AI uses it:** When asked for an overview of a document, or to condense large amounts of text into key points.
    *   **Example Question:** "Provide a summary of the 'Project Phoenix' kickoff meeting notes."

5.  **Entity Extraction Tool**
    *   **Description:** Identifies and extracts specific entities (e.g., names, organizations, dates, locations, product names) from text.
    *   **When AI uses it:** To pull out key data points from documents, especially for populating forms or creating structured reports.
    *   **Example Question:** "List all companies mentioned in the 'Annual Market Analysis' report."

6.  **Sentiment Analysis Tool**
    *   **Description:** Determines the emotional tone (positive, negative, neutral) expressed in a piece of text.
    *   **When AI uses it:** To gauge public or client perception from feedback forms, reviews, or communications.
    *   **Example Question:** "What is the overall sentiment regarding the new software release from customer feedback documents?"

7.  **Comparison Tool**
    *   **Description:** Analyzes two or more documents or data points and identifies their similarities and differences.
    *   **When AI uses it:** For comparative analysis of proposals, reports, or product specifications.
    *   **Example Question:** "Compare the key features of Product A vs. Product B based on their respective brochures."

### Category: Generation Tools
These tools enable the AI to create new content based on available information.

8.  **Document Generation Tool**
    *   **Description:** Populates a predefined template with extracted or provided data to create a new document.
    *   **When AI uses it:** When asked to generate standard documents like contracts, reports, or personalized letters.
    *   **Example Question:** "Generate a service agreement for 'New Client Inc.' using the standard template."

9.  **Report Generation Tool**
    *   **Description:** Compiles information from multiple sources into a structured report format.
    *   **When AI uses it:** For creating custom reports that aggregate data from various documents.
    *   **Example Question:** "Create a quarterly project status report for 'Project Alpha' summarizing progress and risks."

10. **Presentation Generation Tool**
    *   **Description:** Automatically generates presentation slides (e.g., PowerPoint) based on provided content and a template.
    *   **When AI uses it:** For quickly creating slide decks from research documents or summaries.
    *   **Example Question:** "Create a short presentation summarizing the Q1 marketing campaign results."
    *(Note: This is a NEW capability from the `ppt_v1` feature branch.)*

### Category: Knowledge Graph Tools
These tools interact directly with the system's Knowledge Graph to explore relationships and uncover deeper insights.

11. **Graph Query Tool**
    *   **Description:** Queries the Knowledge Graph to find relationships between entities (clients, projects, technologies).
    *   **When AI uses it:** When a question requires understanding connections between different pieces of information or identifying dependencies.
    *   **Example Question:** "Which projects are associated with 'Client Y' and which technologies do they use?"

12. **Relationship Discovery Tool**
    *   **Description:** Identifies new or previously unstated relationships between entities within documents and suggests adding them to the Knowledge Graph.
    *   **When AI uses it:** To enrich the Knowledge Graph further and uncover new insights from newly processed documents.
    *   **Example Question:** "Are there any new inferred connections between 'Supplier Z' and 'Project Omega'?"

### Other Specialized Tools

13. **Anonymization Tool**
    *   **Description:** Replaces sensitive information (names, companies, etc.) in text or documents with generic placeholders.
    *   **When AI uses it:** When asked to provide information in an anonymized format, or before sharing potentially sensitive data externally.
    *   **Example Question:** "Provide an anonymized summary of the client feedback, redacting all personal names."

14. **Document Reprocessing Tool**
    *   **Description:** Triggers a re-analysis and re-enrichment of existing documents, applying the latest AI models and processing techniques.
    *   **When AI uses it:** When the system determines an existing document's insights are outdated or need an update based on new capabilities.
    *   **Example Question:** "Re-enrich all documents related to 'Project Gamma' with the latest entity extraction models."

These tools provide the AI agent with a powerful and flexible set of capabilities, allowing it to adapt to diverse user requests and intelligently navigate the complex information landscape of the Sikich Assistant.