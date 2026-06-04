import { apiFetch, apiUpload } from "./client";
import type {
  DocumentMeta,
  UploadResult,
  PaginatedDocuments,
  BulkOperationResult,
  SearchParams,
  TagsUpdateRequest,
  BulkDeleteRequest,
  BulkTagRequest,
  GenerateDocumentRequest,
  GenerateDocumentResult,
  ReprocessRequest,
  ReprocessResult,
  UploadEventHandler,
  UploadJob,
} from "@/types/api";

/* ── List & Get ───────────────────────────────────────── */

export function listDocuments(tags?: string): Promise<DocumentMeta[]> {
  const params = tags ? `?tags=${encodeURIComponent(tags)}` : "";
  return apiFetch<DocumentMeta[]>(`/documents${params}`);
}

export function getDocument(fileHash: string): Promise<DocumentMeta> {
  return apiFetch<DocumentMeta>(`/documents/${fileHash}`);
}

/* ── Search ───────────────────────────────────────────── */

export function searchDocuments(
  params: SearchParams,
): Promise<PaginatedDocuments> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") qs.set(k, String(v));
  }
  return apiFetch<PaginatedDocuments>(`/documents/search?${qs}`);
}

/* ── Tags ─────────────────────────────────────────────── */

export function listAllTags(): Promise<string[]> {
  return apiFetch<string[]>("/documents/tags");
}

/* ── Upload ───────────────────────────────────────────── */

export function uploadDocuments(
  files: File[],
  tags?: string,
): Promise<UploadResult> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  if (tags) form.append("tags", tags);
  return apiUpload<UploadResult>("/documents/upload", form);
}

/* ── Delete ───────────────────────────────────────────── */

export function deleteDocument(fileHash: string): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/documents/${fileHash}`, {
    method: "DELETE",
  });
}

/* ── Rename ───────────────────────────────────────────── */

/** Relabel a stored document. Content (chunks/embeddings/blob) is untouched —
 *  this is the right action when re-uploading identical bytes under a new
 *  filename instead of paying to re-ingest. */
export function renameDocument(
  fileHash: string,
  newFilename: string,
): Promise<{ old_filename: string; new_filename: string; file_hash: string }> {
  return apiFetch(`/documents/${fileHash}/rename`, {
    method: "PATCH",
    body: JSON.stringify({ new_filename: newFilename }),
  });
}

/* ── Tags ─────────────────────────────────────────────── */

export function updateTags(
  fileHash: string,
  body: TagsUpdateRequest,
): Promise<DocumentMeta> {
  return apiFetch<DocumentMeta>(`/documents/${fileHash}/tags`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

/* ── Bulk Ops ─────────────────────────────────────────── */

export function bulkDelete(
  body: BulkDeleteRequest,
): Promise<BulkOperationResult> {
  return apiFetch<BulkOperationResult>("/documents/bulk-delete", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function bulkTag(body: BulkTagRequest): Promise<BulkOperationResult> {
  return apiFetch<BulkOperationResult>("/documents/bulk-tag", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/* ── Generate ─────────────────────────────────────────── */

export function generateDocument(
  body: GenerateDocumentRequest,
): Promise<GenerateDocumentResult> {
  return apiFetch<GenerateDocumentResult>("/documents/generate", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/* ── Upload Stream ───────────────────────────────────── */

/** Stream upload progress via SSE. Mirrors the streamQuery() pattern. */
export async function uploadDocumentsStream(
  files: File[],
  tags: string | undefined,
  handlers: UploadEventHandler,
): Promise<void> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  if (tags) form.append("tags", tags);

  const res = await fetch("/api/documents/upload/stream", {
    method: "POST",
    body: form,
  });
  if (!res.ok) throw new Error(`Upload stream failed: ${res.status}`);

  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed.startsWith("data: ")) continue;
      const data = trimmed.slice(6);
      if (data === "[DONE]") return;
      try {
        const ev = JSON.parse(data);
        if (ev.type === "start") {
          handlers.onStart(ev.total, [], ev.job_id ?? null);
        } else if (ev.type === "file_start") {
          handlers.onFileStart(ev.name, ev.index, ev.total);
        } else if (ev.type === "step_start") {
          handlers.onStepStart(ev.name, ev.step, ev.label);
        } else if (ev.type === "step_done") {
          handlers.onStepDone(ev.name, ev.step, ev.output);
        } else if (ev.type === "file_done") {
          handlers.onFileDone(ev.name, ev.status, {
            error: ev.error,
            chunks: ev.chunks,
            reason: ev.reason,
            message: ev.message,
            existing: ev.existing,
            candidates: ev.candidates,
          });
        } else if (ev.type === "summary") {
          handlers.onSummary(ev.processed, ev.skipped, ev.failed);
        }
      } catch {
        /* skip malformed SSE lines */
      }
    }
  }
}

/* ── Replace Stream ──────────────────────────────────── */

/** Replace an existing document with a new version. Streams progress via SSE,
 *  reusing the same event shape as uploadDocumentsStream. The final file_done
 *  carries status "replaced" (with new_file_hash) or "failed". */
export async function replaceDocumentStream(
  oldFileHash: string,
  file: File,
  handlers: UploadEventHandler,
): Promise<void> {
  const form = new FormData();
  form.append("old_file_hash", oldFileHash);
  form.append("file", file);

  const res = await fetch("/api/documents/replace/stream", {
    method: "POST",
    body: form,
  });
  if (!res.ok) throw new Error(`Replace stream failed: ${res.status}`);

  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed.startsWith("data: ")) continue;
      const data = trimmed.slice(6);
      if (data === "[DONE]") return;
      try {
        const ev = JSON.parse(data);
        if (ev.type === "start") {
          handlers.onStart(ev.total, [], ev.job_id ?? null);
        } else if (ev.type === "file_start") {
          handlers.onFileStart(ev.name, ev.index, ev.total);
        } else if (ev.type === "step_start") {
          handlers.onStepStart(ev.name, ev.step, ev.label);
        } else if (ev.type === "step_done") {
          handlers.onStepDone(ev.name, ev.step, ev.output);
        } else if (ev.type === "file_done") {
          handlers.onFileDone(ev.name, ev.status, {
            error: ev.error,
            chunks: ev.chunks,
            reason: ev.reason,
            message: ev.message,
          });
        } else if (ev.type === "summary") {
          handlers.onSummary(ev.processed, ev.skipped, ev.failed);
        }
      } catch {
        /* skip malformed SSE lines */
      }
    }
  }
}

/* ── Upload Jobs ─────────────────────────────────────── */

export function fetchUploadJob(jobId: string): Promise<UploadJob> {
  return apiFetch<UploadJob>(`/jobs/upload/${jobId}`);
}

export function fetchRunningUploadJobs(): Promise<{ jobs: UploadJob[]; count: number }> {
  return apiFetch<{ jobs: UploadJob[]; count: number }>("/jobs?job_type=upload&status=running");
}

/* ── Reprocess ───────────────────────────────────────── */

export function submitReprocess(
  body: ReprocessRequest,
): Promise<ReprocessResult> {
  return apiFetch<ReprocessResult>("/reprocess", {
    method: "POST",
    body: JSON.stringify(body),
  });
}
