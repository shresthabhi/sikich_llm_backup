# Background Jobs (NEW)

## TL;DR
Background jobs in the Sikich Assistant are tasks that run behind the scenes without requiring you to wait. This allows you to initiate long-running operations, like large document uploads, anonymization, or re-enrichment, and continue using the system. You can track their progress and status through visual indicators and a job history.

## Business Value at a Glance
- **Users do not have to wait around.** Long tasks like processing 100 documents run in the background while the user keeps working.
- **No lost work if the browser closes.** A job started in the morning keeps running and finishes even if the user closes the tab.
- **Visible progress.** Users always know what is happening and roughly when it will finish.
- **Easy to retry.** If something fails, the user can re-run only the failed pieces, not start everything over.
- **Better use of system resources.** The system paces itself instead of overloading at busy moments.

## Why This Matters
Many advanced functions of the Sikich Assistant, such as processing large documents, performing complex AI analyses, or anonymizing extensive datasets, can take a significant amount of time. If users had to wait for each of these operations to complete, the system would become inefficient and frustrating to use. Background jobs allow for a smooth, uninterrupted user experience, enabling continuous productivity while the system handles demanding tasks discreetly and efficiently.

## What Can Go Wrong
-   **Job Failures:** Background jobs can fail due to various reasons (e.g., corrupted data, system errors, resource limitations), requiring users to check logs or history for details.
-   **Resource Contention:** Too many concurrent background jobs can consume significant system resources, potentially slowing down foreground operations or other jobs.
-   **Lack of Visibility:** If progress indicators are not clear or the job history is hard to access, users might be unaware of job status, leading to uncertainty.
-   **Stalled Jobs:** A job might get stuck in a "pending" or "in progress" state indefinitely, requiring manual intervention to terminate or restart.
-   **Data Inconsistencies:** If a job fails partially, it might leave the system in an inconsistent state, requiring a full re-run or manual cleanup.
-   **Notification Overload:** Too many notifications for job updates can become distracting.

## What background jobs are: long-running tasks that don't block the user

A "background job" is essentially a task that is initiated by a user or the system but runs independently, without requiring the user to remain on the same screen or wait for its completion. Think of it like sending an email: once you hit "send," you don't have to wait for it to reach the recipient; you can immediately move on to other tasks.

In the context of the Sikich Assistant, these are typically operations that:
-   **Take significant time:** Such as processing large documents, running comprehensive anonymization on many files, or re-indexing entire sections of the knowledge base.
-   **Are resource-intensive:** Requiring a lot of computing power, memory, or network bandwidth.
-   **Don't require immediate user interaction:** Once started, they can proceed on their own.

By running these tasks in the background, the user interface remains responsive, and you can continue to browse, search, or perform other operations while the system works on your request.

## Examples: anonymization runs, entity extraction

Common examples of processes that run as background jobs in the Sikich Assistant include:

-   **Document Upload & Processing:** While initial steps might provide real-time progress (e.g., fingerprinting, saving), the deeper AI enrichment (summarizing, entity extraction, knowledge graph building) for large documents often transitions to a background job.
-   **Anonymization Runs:** When you trigger an anonymization process for a document or a batch of documents, the actual detection and replacement of sensitive data occur in the background.
-   **Entity Extraction:** If new entity types are configured or a specific document needs re-analysis for entities, this process can be queued as a background job.
-   **Document Reprocessing:** Re-enriching existing documents with new AI models or updated algorithms is a typical background operation.
-   **Bulk Operations:** Deleting or re-tagging many documents simultaneously will usually be managed as a background job to prevent the user interface from freezing.

## Progress indicators in the header

To keep you informed without interrupting your workflow, the Sikich Assistant provides subtle yet clear **progress indicators** in a prominent location, often in the application header or a dedicated sidebar. These indicators might include:

-   **A spinning icon or loading bar:** To show that background activity is ongoing.
-   **A numerical counter:** Indicating how many jobs are currently running or pending.
-   **Brief status messages:** For instance, "1 job in progress," or "Anonymization complete."

Clicking on these indicators often expands a panel or navigates you to a dedicated "Job History" page for more detailed information.

## Job history and status tracking

For a comprehensive overview, the Sikich Assistant includes a **Job History** feature. This is a dedicated section (e.g., a page or a modal window) where you can:

-   **View all past and current background jobs:** A list of all operations you've initiated.
-   **Check the status of each job:** Common statuses include:
    *   **Pending:** The job is waiting to start.
    *   **In Progress:** The job is currently running.
    *   **Completed:** The job finished successfully.
    *   **Failed:** The job encountered an error and did not complete.
    *   **Cancelled:** The job was manually stopped by a user.
-   **Access details:** For each job, you can typically see:
    *   **Job type:** (e.g., "Document Upload," "Anonymization," "Reprocessing").
    *   **Start and end times.**
    *   **Associated documents/files.**
    *   **Error messages:** If a job failed, detailed error information to help diagnose the issue.

This detailed history provides full transparency and control over all long-running processes within the system, ensuring you're always aware of the state of your data.