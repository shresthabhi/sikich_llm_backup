import { useQuery, useMutation, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import {
  searchDocuments,
  uploadDocuments,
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
} from "@/types/api";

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
