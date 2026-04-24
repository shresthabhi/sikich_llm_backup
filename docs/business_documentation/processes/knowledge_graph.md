# Knowledge Graph

## TL;DR
The Sikich Assistant automatically builds a dynamic "map of connections" called a Knowledge Graph. This graph links together key entities like clients, projects, technologies, and documents, helping you visualize relationships, uncover hidden insights, and navigate your information more intuitively than traditional search.

## Business Value at a Glance
- **See the big picture across all documents.** Instantly see every project a client has, or every engagement that used a specific technology.
- **Surface insights nobody held in their head.** Relationships across years of work become visible in seconds.
- **Better answers to "have we done this before?"** The system can reach into the connections, not just the words.
- **Stronger sales conversations.** Quickly pull "we have done X for clients similar to this prospect" with real evidence.
- **Onboards new hires faster.** A new consultant can explore the firm's history visually instead of asking around.
- **Built automatically.** No analyst spends time mapping relationships — the system does it during upload.

## Why This Matters
The Knowledge Graph elevates information discovery beyond simple keyword searches. It reveals the intricate relationships between different pieces of information across your entire document repository, allowing you to understand context, identify dependencies, and uncover insights that would be impossible to find otherwise. This interconnected view helps in strategic decision-making, understanding complex project landscapes, and improving overall data literacy within the organization.

## What Can Go Wrong
-   **Inaccurate Connections:** If entity extraction or relationship detection makes errors, the graph can contain misleading or incorrect connections.
-   **Missing Entities/Relationships:** The graph might be incomplete if the AI fails to identify all relevant entities or the links between them.
-   **Overly Complex Graph:** A graph with too many undifferentiated connections can become overwhelming and difficult to interpret.
-   **Performance Issues:** For very large datasets, querying or visualizing the knowledge graph might become slow.
-   **Lack of User Adoption:** If the benefits are not clearly communicated, users might not utilize the graph explorer, missing out on its value.
-   **Data Silos Persistence:** If some document types are not properly integrated, parts of the knowledge graph might remain isolated, preventing a holistic view.

## Plain explanation: map of connections between clients, projects, technologies, documents

Imagine you have a vast library, and each book (document) contains information about many different things: clients you work with, projects you've undertaken, technologies you use, and various topics.

A traditional search might tell you which books mention "Client A." But the Knowledge Graph goes further. It's like having a super-intelligent librarian who not only knows which books mention "Client A" but also:
-   Which **projects** "Client A" is involved in.
-   Which **technologies** were used for those projects.
-   Which **other clients** have similar project needs or technology stacks.
-   Which **documents** specifically detail the agreements, designs, or outcomes related to those connections.

It draws lines between all these different "things" (entities) to show how they are related. So, you don't just find a document; you find a document *in the context of* a client, a project, and a technology.

## Auto-built during upload

The Knowledge Graph isn't something you have to manually create. It's automatically built and continuously updated by the Sikich Assistant during the document upload and enrichment process.

Here's how it happens:
1.  **Entity Extraction:** As documents are processed, the AI identifies key entities (e.g., "Sikich Corp" as an organization, "Project Phoenix" as a project, "Azure" as a technology, "John Doe" as a person).
2.  **Relationship Detection:** The AI then analyzes the text and context to determine how these entities are connected. For instance, if a document discusses "Sikich Corp" implementing "Project Phoenix" using "Azure," the system infers relationships like: "Sikich Corp" `IS_CLIENT_FOR` "Project Phoenix" and "Project Phoenix" `USES` "Azure."
3.  **Graph Population:** These identified entities and their relationships are then added to the central Knowledge Graph.

Every new document you upload enriches the graph, adding new nodes and connections, making the overall knowledge base more intelligent and interconnected.

## Structured vs dynamic graph data

The Knowledge Graph contains two main types of data:

-   **Structured Graph Data:** This includes relationships that are clearly defined and often consistent across documents, like `IS_CLIENT_FOR`, `USES`, `PART_OF`, etc. These relationships form the backbone of the graph and are essential for consistent querying and visualization. This data is often explicitly modeled and refined.
-   **Dynamic Graph Data:** This refers to the more fluid, context-dependent connections that the AI discovers on the fly. For example, two seemingly unrelated documents might be dynamically linked because they both discuss a rare industry trend or a specific niche technology. These dynamic links might not fit into a pre-defined relationship type but are still valuable for uncovering new insights. The system can dynamically discover these relationships to provide a richer understanding.

## Explorer page

To make the power of the Knowledge Graph accessible, the Sikich Assistant provides a dedicated **"Graph Explorer" page**. This is a visual interface where users can:

-   **Visualize Connections:** See a graphical representation of entities and their relationships. You might start with "Client A" and see all the projects connected to them, then click on a project to see the technologies or people involved.
-   **Interactive Navigation:** Click on nodes (entities) to expand their connections, filter by relationship types, or highlight specific paths.
-   **Discover Insights:** Uncover indirect relationships that might not be obvious from a simple document search (e.g., finding out that two seemingly unrelated projects share a common technology or key person).
-   **Query the Graph:** Pose questions directly to the graph, such as "Show me all projects associated with 'Client B' that used 'Power BI'."

The Explorer page turns your document repository into an interactive, interconnected knowledge base, helping you make sense of complex information landscapes.