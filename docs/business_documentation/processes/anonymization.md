# Anonymization (NEW)

## TL;DR
The Anonymization feature in Sikich Assistant replaces sensitive information like names, company names, or other personal data with consistent, artificial placeholders. This is crucial for sharing documents or AI-generated answers externally without exposing confidential details, ensuring privacy and compliance, especially in "anonymized mode."

## Why This Matters
Data privacy and confidentiality are paramount, especially in professional and client-facing environments. Anonymization allows organizations to leverage the power of their documents for internal analysis, AI question-answering, or even external sharing without risking the exposure of sensitive client, employee, or proprietary information. It helps maintain trust, comply with privacy regulations (like GDPR or HIPAA), and enables broader, safer use of internal knowledge assets.

## What Can Go Wrong
-   **Incomplete Anonymization:** Some sensitive entities might be missed by the detection process, leading to accidental exposure.
-   **Over-Anonymization:** Non-sensitive but important information might be incorrectly flagged and anonymized, reducing the utility of the document.
-   **Inconsistent Placeholders:** If placeholders are not consistently applied (e.g., "Client A" is sometimes "PERSON1" and sometimes "ORG3"), it can lead to confusion and break contextual understanding.
-   **Performance Overhead:** Anonymization can be a compute-intensive process, potentially slowing down document processing or AI response times.
-   **Approval Workflow Delays:** Manual review steps in the approval workflow can introduce bottlenecks, especially for large volumes of documents.
-   **Reversibility Issues:** If anonymization is meant to be reversible for internal use, a breakdown in the mapping system could lead to irreversible changes or loss of original data.
-   **Security Vulnerabilities:** Weak implementation could allow sophisticated attacks to de-anonymize data.

## What anonymization does: replaces real names, companies, and sensitive data with placeholders

At its core, anonymization in the Sikich Assistant is about identifying and redacting sensitive entities within your documents. When you choose to anonymize a document or an AI-generated answer, the system automatically detects instances of:
-   **Names of individuals** (e.g., "John Doe" becomes `PERSON1`).
-   **Company names** (e.g., "Sikich Corp" becomes `ORG2`).
-   **Locations, dates, phone numbers, email addresses**, or other potentially identifiable information.

Once detected, these sensitive pieces of data are replaced with generic, non-identifiable placeholders. Importantly, these placeholders are **consistent**. So, if "Sikich Corp" appears multiple times in a document, it will always be replaced by the same placeholder, e.g., `ORG2`, maintaining contextual understanding while preserving privacy.

## Why: sharing documents or AI answers externally without exposing client names

The primary motivation for anonymization is to enable secure sharing and broad utilization of information. For example:
-   A consultant wants to share a project report with a potential new client, but the report contains details about an existing client. Anonymization allows sharing the methodology and results without revealing the identity of the original client.
-   An AI-generated answer to a business question might inadvertently pull specific client names or proprietary financial figures from internal documents. Anonymization ensures these answers can be safely distributed.
-   Compliance with data protection regulations often requires redacting personal identifiable information (PII) before documents are used for training, analysis, or shared with third parties.

## User perspective: toggle anonymized mode, system detects entities, replaces with consistent placeholders

From the user's interface, interacting with anonymization is designed to be seamless:

1.  **Toggle Anonymized Mode:** In contexts where sensitive information might be displayed (e.g., viewing a document, receiving an AI answer), there will be a clear toggle or setting to switch between "normal" and "anonymized" views. When "anonymized mode" is active, the system automatically applies the redaction.
2.  **System Detects Entities:** Behind the scenes, sophisticated entity detection AI models scan the document or AI response for predefined categories of sensitive information.
3.  **Replaces with Consistent Placeholders:** Each detected sensitive entity is replaced with a unique, consistent placeholder (e.g., `PERSON1`, `ORG_CLIENT`). This consistency is key – `PERSON1` will always refer to the same individual throughout a given anonymized document or conversation, making the content still readable and understandable.

## Approval workflow: review detected entities, approve/reject, bulk operations

For documents requiring a higher degree of oversight or when manually curating anonymization, an approval workflow is available:

1.  **Review Detected Entities:** Before final anonymization, users or designated reviewers can see a list of all entities that the system has flagged as sensitive.
2.  **Approve/Reject:** For each detected entity, the reviewer can decide to:
    *   **Approve:** Confirm that the entity should be anonymized.
    *   **Reject:** Mark the entity as non-sensitive, meaning it will not be replaced by a placeholder. This is useful if the AI sometimes flags common terms that are not actually sensitive in context.
3.  **Bulk Operations:** For efficiency, the system supports bulk approval or rejection of similar entities across multiple documents or within a single large document. This allows reviewers to quickly process many items at once.
4.  **Custom Placeholders:** In some advanced scenarios, users might be able to define custom placeholders or mapping rules (e.g., always replace "XYZ Company" with "Generic Partner Inc.").

This workflow ensures a balance between automation and human oversight, allowing for accurate and controlled anonymization.

## Background processing with progress indicators

Anonymization, especially for large documents or batches of files, can be a time-consuming process. Therefore, it is handled as a **background job**.

-   Users can initiate an anonymization request and continue working on other tasks.
-   The system provides **progress indicators** (often in the header or a dedicated jobs panel) to show the status of the anonymization job, similar to document uploads.
-   Once the background process is complete, the user receives a notification, and the anonymized version of the document or data becomes available.
*(See: [Background Jobs](../processes/background_jobs.md) for more details)*