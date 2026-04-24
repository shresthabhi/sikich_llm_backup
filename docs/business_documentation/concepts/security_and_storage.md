# Security and Storage

## TL;DR
The Sikich Assistant securely stores your documents and their associated metadata in a robust cloud environment. Files are kept in encrypted cloud storage, while metadata and AI-generated insights reside in a specialized search engine and a graph database. Access to original files is managed via temporary, secure links, ensuring data protection and privacy.

## Why This Matters
Security and robust storage are foundational to any enterprise document management system. Users entrust sensitive and valuable information to the Sikich Assistant, and they need assurance that this data is protected from unauthorized access, loss, or corruption. Reliable storage ensures business continuity, compliance with data protection regulations, and maintains user trust, making the entire system a dependable and secure platform for managing critical organizational knowledge.

## What Can Go Wrong
-   **Unauthorized Access:** Weak authentication or access controls could lead to sensitive documents being viewed by unauthorized individuals.
-   **Data Breaches:** Vulnerabilities in storage or database systems could expose large volumes of sensitive information to external threats.
-   **Data Loss:** Failures in backup or replication mechanisms could lead to irreversible loss of documents or metadata.
-   **Compliance Violations:** Inadequate security measures or data handling practices could result in violations of regulatory requirements (e.g., GDPR, HIPAA).
-   **Performance Degradation:** Poorly managed storage or database configurations could lead to slow retrieval times, impacting user experience.
-   **Vendor Lock-in:** Over-reliance on a single cloud provider's proprietary services without a clear exit strategy could pose long-term risks.
-   **Cost Overruns:** Inefficient storage management or excessive data transfer can lead to unexpected cloud infrastructure costs.

## Where files/metadata/indexes live, temporary secure links, auth planned but not implemented

The Sikich Assistant utilizes a distributed and specialized approach to store different types of data, ensuring optimal performance, scalability, and security.

### Where Data Lives

1.  **Original Files (Cloud Storage):**
    *   **What it is:** Your actual document files (PDFs, DOCX, etc.) are stored in highly secure cloud storage. This is analogous to a digital safe deposit box.
    *   **Characteristics:** This storage is designed for durability, availability, and cost-effectiveness. All data at rest in this storage is **encrypted**, meaning it's scrambled and unreadable without the correct decryption key.
    *   **Example:** Think of services like Azure Blob Storage, which offers robust, scalable, and secure object storage.

2.  **Metadata and Text Content (Search Engine):**
    *   **What it is:** The extracted text content from your documents, along with their rich metadata (like author, date, categories, AI-extracted entities, summaries), is stored in a specialized search engine.
    *   **Characteristics:** This type of storage is optimized for fast and complex querying, enabling the advanced search features of the Sikich Assistant. It allows for quick retrieval of relevant document chunks and metadata.
    *   **Example:** Services like Azure AI Search (formerly Azure Cognitive Search) are designed for this purpose.

3.  **Knowledge Graph (Graph Database):**
    *   **What it is:** The interconnected web of entities and relationships (the Knowledge Graph) is stored in a dedicated graph database.
    *   **Characteristics:** Graph databases are specifically designed to efficiently store and query highly connected data, making them ideal for the Sikich Assistant's ability to uncover complex relationships between information.
    *   **Example:** Azure Cosmos DB's Gremlin API or other graph database solutions.

### Temporary Secure Links

To ensure that original document files are accessed securely and only by authorized users, the Sikich Assistant employs a system of **temporary, secure links** for file access:

-   **No Direct Public Access:** Original document files are never directly exposed to the public internet.
-   **On-Demand Access:** When a user requests to view or download an original document (e.g., by clicking on a link in the UI), the system first verifies their authorization.
-   **Time-Limited URL Generation:** If authorized, the system generates a unique, time-limited, and cryptographically signed URL (often called a Shared Access Signature or SAS URL in cloud environments).
-   **Secure Download/View:** This temporary URL grants access to *only that specific file* for a very short duration (e.g., a few minutes). After the time expires, the link becomes invalid.
-   **Purpose:** This mechanism significantly reduces the risk of unauthorized access or widespread data exposure if a link were accidentally shared or intercepted.

### Auth planned but not implemented

It's important to note that while the infrastructure for secure storage is in place, a comprehensive **authentication (Auth) system** for user login and granular access control is currently planned but not fully implemented. This means:
-   The current system relies on infrastructure-level security and access controls for its components.
-   Future developments will introduce robust user authentication (e.g., single sign-on, multi-factor authentication) and fine-grained authorization (e.g., role-based access control where different users or groups have different permissions to view, edit, or delete specific documents or data types).

Once implemented, the authentication system will provide an additional, critical layer of security, controlling who can access which features and data within the Sikich Assistant.