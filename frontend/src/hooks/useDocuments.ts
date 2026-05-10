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

    const handlers: UploadEventHandler = {
      onStart: (_total, _fileNames, jobId) => {
        if (jobId) setActiveJobId(jobId);
        // Pre-populate all files as queued using the known files array
        setUploadSession({
          total: files.length,
          processed: 0,
          skipped: 0,
          failed: 0,
          files: files.map((f) => ({ name: f.name, stage: "queued" as UploadFileStage, steps: [] })),
          done: false,
        });
      },

      onFileStart: (name) => {
        updateUploadFile(name, (f) => ({ ...f, stage: "active" as UploadFileStage }));
      },

      onStepStart: (name, step, label) => {
        updateUploadFile(name, (f) => ({
          ...f,
          steps: [
            ...f.steps,
            { id: step as UploadStepId, label, state: "active" as const },
          ],
        }));
      },

      onStepDone: (name, step, output) => {
        updateUploadFile(name, (f) => ({
          ...f,
          steps: f.steps.map((s) =>
            s.id === step ? { ...s, state: "done" as const, output } : s,
          ),
        }));
      },

      onFileDone: (name, status, extra) => {
        updateUploadFile(name, (f) => ({
          ...f,
          stage: status as UploadFileStage,
          ...(extra?.chunks !== undefined ? { chunks: extra.chunks } : {}),
          ...(extra?.error ? { error: extra.error } : {}),
          ...(extra?.reason ? { reason: extra.reason } : {}),
        }));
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
      await uploadDocumentsStream(files, tags, handlers);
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
