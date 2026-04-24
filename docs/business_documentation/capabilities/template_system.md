# Template System

## TL;DR
The Template System in Sikich Assistant provides a powerful way to automate document creation. It utilizes pre-designed templates with placeholder variables that the AI can intelligently fill using existing data or user input. This allows for rapid and consistent generation of documents like contracts, proposals, or reports, significantly reducing manual effort.

## Why This Matters
Manual document creation, especially for routine business documents, is time-consuming, prone to errors, and often results in inconsistencies. The Template System addresses these challenges by automating the process. It ensures:
-   **Consistency:** All generated documents adhere to predefined standards and branding.
-   **Efficiency:** Reduces the time and effort required to create new documents, freeing up valuable human resources.
-   **Accuracy:** Minimizes human error by leveraging structured data and AI for variable population.
-   **Scalability:** Allows for the rapid generation of many documents, even for large-scale operations.
-   **Compliance:** Helps ensure that critical documents meet legal and internal compliance standards through approved templates.

## What Can Go Wrong
-   **Outdated Templates:** If templates are not regularly updated, generated documents might contain obsolete information or formatting.
-   **Incorrect Variable Mapping:** Errors in template design or data input can lead to variables being populated with the wrong information.
-   **Complex Template Design:** Overly complex templates can be difficult to manage, leading to errors in variable recognition or generation.
-   **AI Misinterpretation of Variables:** If AI is used for auto-populating variables, it might misinterpret context and provide incorrect suggestions.
-   **Formatting Inconsistencies:** Despite templates, minor formatting issues can sometimes arise in generated documents that require manual adjustment.
-   **Security Risks:** If sensitive information is inadvertently included in template placeholders or if templates are not securely managed, there's a risk of data exposure.
-   **User Error:** Users might select the wrong template or provide incorrect input for variables, leading to an incorrect final document.

## Available templates, how variables work, requesting new templates

### Available Templates

The Sikich Assistant maintains a library of pre-designed templates tailored for various business needs. These can include:
-   **Legal Documents:** Contracts, Non-Disclosure Agreements (NDAs), Service Level Agreements (SLAs).
-   **Sales & Marketing:** Proposals, Quotes, Marketing letters, Product sheets.
-   **Human Resources:** Offer letters, Employee handbooks, Performance reviews.
-   **Project Management:** Project charters, Status reports, Meeting minutes.

Users can browse this library and select the template that best fits their current document creation needs. Each template typically has a clear name and a brief description of its purpose.

### How Variables Work

Templates are built with **placeholder variables**. These are special markers within the document that indicate where specific pieces of information should be inserted. They act like empty fields that get filled in when a document is generated.

**Example:**
Instead of a blank line for a client's name, a template might contain `{{client_name}}`. When generating a document for "Sikich Corp," this variable would be replaced with "Sikich Corp."

The system identifies these variables and, during the document generation process:
1.  **Extracts Requirements:** It understands what kind of information each variable needs (e.g., text, date, number, list).
2.  **Suggests Data:** Using AI, it can suggest values for variables by looking at existing documents, metadata, or the Knowledge Graph. For example, if you're creating a contract for a known client, it might auto-suggest the client's address and contact person.
3.  **Prompts for Input:** If the system cannot confidently auto-fill a variable, or if a variable requires specific user input, it will prompt the user through an intuitive form.
4.  **Populates Template:** Once all variables are resolved, the system fills them into the template to create the final document.

### Requesting New Templates

As business needs evolve, new types of documents or updated formats for existing ones may be required. The Sikich Assistant supports a process for **requesting new templates** (or modifications to existing ones):

1.  **User Submission:** Users can submit requests or specifications for new templates. This might involve providing a sample document, outlining the required variables, and detailing the desired layout.
2.  **Template Design & Configuration:** An administrator or template designer works to create the new template, ensuring it includes the correct placeholder variables and adheres to the system's generation standards. This often involves using a dedicated tool to mark up the template with variable definitions and logic.
3.  **Approval & Publication:** Once designed and tested, the new template is reviewed for accuracy and compliance, and then published to the template library, making it available for all authorized users.

This mechanism ensures that the Template System remains flexible and continuously grows to meet the diverse document generation needs of the organization.
*(See: [Document Generation](../processes/document_generation.md) for a detailed walkthrough of the document generation process using templates.)*