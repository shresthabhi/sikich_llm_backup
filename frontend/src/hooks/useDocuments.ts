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
  const { setUploadSession, setUploadProgress, updateUploadFile } = useFileStore();
  const [isStreaming, setIsStreaming] = useState(false);

  const start = async (files: File[], tags?: string) => {
    setIsStreaming(true);
    setUploadProgress("uploading");

    const handlers: UploadEventHandler = {
      onStart: (_total, _fileNames) => {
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
