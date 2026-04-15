# Document Generation

## TL;DR
The Sikich Assistant can automatically generate new documents using pre-defined templates. Users select a template, provide or confirm values for placeholder variables, and the system uses a 9-step AI workflow to populate the document, which can then be downloaded. The system also supports uploading and managing these templates.

## Why This Matters
Automated document generation significantly boosts productivity by eliminating the need to manually create repetitive documents such such as legal agreements, proposals, reports, or personalized communications. It ensures consistency, reduces human error, and frees up valuable time for more strategic tasks. By integrating AI into this process, the system can intelligently assist in filling variables, making the creation of complex documents faster and more accurate.

## What Can Go Wrong
-   **Incorrect Variable Mapping:** If the wrong information is provided for a variable, the generated document will be incorrect.
-   **Missing Variables:** If required variables are not supplied, the document generation might fail or produce incomplete content.
-   **Template Errors:** Poorly designed or malformed templates can lead to generation failures or unexpected formatting issues in the final document.
-   **AI Misinterpretation:** The AI might misinterpret context when suggesting or populating variables, leading to irrelevant or incorrect content.
-   **Slow Generation:** Very large or complex documents with many variables might take a longer time to generate.
-   **Formatting Issues:** The final generated document might have minor formatting discrepancies that require manual adjustment.
-   **Security Risks:** If templates are not managed securely, there's a risk of sensitive information being exposed or misused through generated documents.

## Templates with Placeholder Variables

Document generation relies on **templates**. A template is a pre-formatted document (e.g., a contract, a proposal, a letter) that contains **placeholder variables**. These variables are special tags (e.g., `{{client_name}}`, `{{project_start_date}}`, `{{total_cost}}`) that indicate where specific pieces of information should be inserted.

When a document is generated, the system replaces these placeholder variables with actual data, creating a personalized and complete document.

## 9-Step AI Workflow

The document generation process involves a sophisticated 9-step AI workflow to ensure accuracy and efficiency:

1.  **Template Selection:** The user chooses a desired template from an available list.
2.  **Variable Identification:** The system analyzes the chosen template to identify all embedded placeholder variables.
3.  **Data Collection/Suggestion:** For each variable, the AI attempts to:
    *   **Auto-populate:** Draw information from existing documents or the knowledge graph (e.g., if generating a contract for "Client X," it might pull "Client X's" address from a client profile document).
    *   **Suggest:** Offer intelligent suggestions based on context or common patterns.
    *   **Prompt User:** If data is missing or ambiguous, the user is prompted to manually enter the required information.
4.  **User Review & Input:** The user reviews the auto-populated and suggested variables, making any necessary edits or providing missing data through an intuitive form.
5.  **Variable Validation:** The system performs checks to ensure that all required variables have valid inputs (e.g., a date field receives a date, not text).
6.  **Content Synthesis (if applicable):** For more advanced templates, the AI might synthesize narrative content or paragraphs based on the provided variables and broader context, rather than just inserting words.
7.  **Document Assembly:** The system combines the template structure with the populated variables and AI-generated content to create the final document.
8.  **Formatting & Finalization:** The generated document is formatted according to the template's specifications and prepared for download.
9.  **Download & Storage:** The user can download the newly generated document. Optionally, a copy can be stored within the Sikich Assistant, complete with metadata, for future reference and searchability.

## What the user sees (form, variables, generated download)

From the user's perspective, the process is streamlined and intuitive:

1.  **Template Selection Page:** A clear interface to browse and select from available document templates. Each template might have a brief description.
2.  **Variable Input Form:** After selecting a template, the user is presented with a dynamic form. This form lists all the placeholder variables found in the template. Some fields might be pre-filled by the AI with suggested information, while others require direct user input. The form includes clear labels and input types (e.g., text box, date picker, dropdown).
3.  **Generated Document Preview/Download:** Once all variables are confirmed, a button initiates the generation. After a short processing time, the user is provided with a link to download the completed document (e.g., as a DOCX or PDF file). A preview might also be available.

## Template Upload and Management (NEW from doc_feature branch)

The system now includes robust capabilities for managing document templates:

-   **Upload Templates:** Authorized users can upload new templates to the system. These templates are typically designed with specific placeholder variable syntax that the Sikich Assistant understands.
-   **Template Library:** A dedicated section allows users to view, categorize, and search through all available templates.
-   **Version Control:** The system can manage different versions of templates, ensuring that document generation always uses the most current or a specifically chosen older version.
-   **Variable Mapping Editor:** Tools are available to define and map the placeholder variables within uploaded templates, linking them to potential data sources or defining their expected input types.

This new functionality ensures that the document generation feature is highly flexible and can be adapted to evolving business needs by easily adding or updating templates.
