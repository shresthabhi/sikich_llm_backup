import { useState } from "react";
import { useQuery, useMutation, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import {
  searchDocuments,
  uploadDocuments,
  uploadDocumentsStream,
  deleteDocument,
  updateTags,
  bulkDelete,
  bulkTag,
  submitReprocess,
  fetchUploadJob,
  fetchRunningUploadJobs,
  listAllTags,
} from "@/api/documents";
import type {
  SearchParams,
  PaginatedDocuments,
  UploadResult,
  DocumentMeta,
  BulkOperationResult,
  ReprocessRequest,
  ReprocessResult,
  UploadEventHandler,
  UploadFileStage,
  UploadStepId,
  UploadJob,
} from "@/types/api";
import { useFileStore } from "@/stores/fileStore";

const DOCS_KEY = "documents";

export function useSearchDocuments(params: SearchParams) {
  return useQuery<PaginatedDocuments>({
    queryKey: [DOCS_KEY, "search", params],
    queryFn: () => searchDocuments(params),
    placeholderData: keepPreviousData,
  });
}

export function useAllTags() {
  return useQuery<string[]>({
    queryKey: [DOCS_KEY, "tags"],
    queryFn: listAllTags,
    staleTime: 30_000,
  });
}

export function useUploadDocuments() {
  const qc = useQueryClient();
  return useMutation<UploadResult, Error, { files: File[]; tags?: string }>({
    mutationFn: ({ files, tags }) => uploadDocuments(files, tags),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [DOCS_KEY] });
    },
  });
}

export function useDeleteDocument() {
  const qc = useQueryClient();
  return useMutation<{ deleted: boolean }, Error, string>({
    mutationFn: (hash) => deleteDocument(hash),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [DOCS_KEY] });
    },
  });
}

export function useUpdateTags() {
  const qc = useQueryClient();
  return useMutation<
    DocumentMeta,
    Error,
    { fileHash: string; tags: string[] }
  >({
    mutationFn: ({ fileHash, tags }) => updateTags(fileHash, { tags }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [DOCS_KEY] });
    },
  });
}

export function useBulkDelete() {
  const qc = useQueryClient();
  return useMutation<BulkOperationResult, Error, string[]>({
    mutationFn: (file_hashes) => bulkDelete({ file_hashes }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [DOCS_KEY] });
    },
  });
}

export function useBulkTag() {
  const qc = useQueryClient();
  return useMutation<BulkOperationResult, Error, { hashes: string[]; tags: string[] }>({
    mutationFn: ({ hashes, tags }) =>
      bulkTag({ file_hashes: hashes, tags }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [DOCS_KEY] });
    },
  });
}

export function useReprocess() {
  const qc = useQueryClient();
  return useMutation<ReprocessResult, Error, ReprocessRequest>({
    mutationFn: (body) => submitReprocess(body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [DOCS_KEY] });
    },
  });
}

export function useUploadStream() {
  const qc = useQueryClient();
  const { setUploadSession, setUploadProgress, updateUploadFile, setActiveJobId } = useFileStore();
  const [isStreaming, setIsStreaming] = useState(false);

  const start = async (files: File[], tags?: string) => {
    setIsStreaming(true);
    setUploadProgress("uploading");

    // Assign a stable client id per File up-front. Two files with the same
    // name still get distinct rows.
    const genId = () =>
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
    const fileIds = files.map(() => genId());

    const handlers: UploadEventHandler = {
      onStart: (_total, _fileNames, jobId, ingestJobId) => {
        if (jobId) setActiveJobId(jobId);
        setUploadSession({
          total: files.length,
          processed: 0,
          skipped: 0,
          failed: 0,
          ingestJobId: ingestJobId ?? null,
          files: files.map((f, i) => ({
            id: fileIds[i],
            name: f.name,
            stage: "queued" as UploadFileStage,
            steps: [],
          })),
          done: false,
        });
      },

      onFileStart: (id, name) => {
        updateUploadFile(
          id,
          (f) => ({ ...f, fileId: id, stage: "active" as UploadFileStage }),
          name,
        );
      },

      onStepStart: (id, name, step, label) => {
        updateUploadFile(
          id,
          (f) => ({
            ...f,
            steps: [
              ...f.steps,
              { id: step as UploadStepId, label, state: "active" as const },
            ],
          }),
          name,
        );
      },

      onStepDone: (id, name, step, output) => {
        updateUploadFile(
          id,
          (f) => ({
            ...f,
            steps: f.steps.map((s) =>
              s.id === step ? { ...s, state: "done" as const, output } : s,
            ),
          }),
          name,
        );
      },

      onFileDone: (id, name, status, extra) => {
        updateUploadFile(
          id,
          (f) => ({
            ...f,
            stage: status as UploadFileStage,
            ...(extra?.chunks !== undefined ? { chunks: extra.chunks } : {}),
            ...(extra?.error ? { error: extra.error } : {}),
            ...(extra?.reason ? { reason: extra.reason } : {}),
            ...(extra?.reasonCode ? { reasonCode: extra.reasonCode } : {}),
            ...(extra?.reasonLabel ? { reasonLabel: extra.reasonLabel } : {}),
            ...(extra?.reasonDetail ? { reasonDetail: extra.reasonDetail } : {}),
            ...(extra?.severity ? { severity: extra.severity } : {}),
            ...(extra?.hint ? { hint: extra.hint } : {}),
            ...(extra?.fileHash ? { fileHash: extra.fileHash } : {}),
            ...(extra?.duplicateOf ? { duplicateOf: extra.duplicateOf } : {}),
            ...(extra?.errorClass ? { errorClass: extra.errorClass } : {}),
          }),
          name,
        );
      },

      onSummary: (processed, skipped, failed) => {
        const current = useFileStore.getState().uploadSession;
        if (current) {
          setUploadSession({ ...current, processed, skipped, failed, done: true });
        }
        setUploadProgress("done");
        setActiveJobId(null);
        qc.invalidateQueries({ queryKey: [DOCS_KEY] });
        setTimeout(() => setUploadProgress("idle"), 4000);
      },
    };

    try {
      await uploadDocumentsStream(files, tags, handlers, fileIds);
    } catch {
      setUploadProgress("error");
    } finally {
      setIsStreaming(false);
    }
  };

  return { start, isStreaming };
}

/**
 * Poll for a running upload job's progress. Use when the user navigated
 * away during an upload and returns to the files tab.
 */
export function useUploadJobPoller() {
  const qc = useQueryClient();
  const { setUploadSession, setUploadProgress, setActiveJobId } = useFileStore();
  const activeJobId = useFileStore((s) => s.activeJobId);
  const isStreaming = useFileStore((s) => s.uploadProgress === "uploading");

  // Poll for running upload jobs on mount (catches jobs started in a previous session)
  const runningQuery = useQuery<{ jobs: UploadJob[]; count: number }>({
    queryKey: ["upload-jobs", "running"],
    queryFn: fetchRunningUploadJobs,
    enabled: !activeJobId && !isStreaming,
    refetchInterval: 5000,
  });

  // If we found a running job we didn't know about, adopt it
  const runningJob = runningQuery.data?.jobs?.[0];
  if (runningJob && !activeJobId && !isStreaming) {
    setActiveJobId(runningJob.job_id);
    setUploadProgress("uploading");
    setUploadSession({
      total: runningJob.progress_total,
      processed: runningJob.items_processed,
      skipped: runningJob.items_skipped,
      failed: runningJob.items_failed,
      files: [],
      done: false,
    });
  }

  // Poll the specific job for progress updates
  useQuery<UploadJob>({
    queryKey: ["upload-job", activeJobId],
    queryFn: () => fetchUploadJob(activeJobId!),
    enabled: !!activeJobId && !isStreaming,
    refetchInterval: 3000,
    select: (job: UploadJob) => {
      const current = useFileStore.getState().uploadSession;
      if (current) {
        setUploadSession({
          ...current,
          processed: job.items_processed,
          skipped: job.items_skipped,
          failed: job.items_failed,
          total: job.progress_total,
          done: job.status !== "running",
        });
      }

      if (job.status === "completed" || job.status === "failed") {
        setUploadProgress(job.status === "completed" ? "done" : "error");
        setActiveJobId(null);
        qc.invalidateQueries({ queryKey: [DOCS_KEY] });
        setTimeout(() => setUploadProgress("idle"), 4000);
      }

      return job;
    },
  });
}
