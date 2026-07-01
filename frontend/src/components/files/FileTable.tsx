import { useState } from "react";
import type { DocumentMeta } from "@/types/api";
import { useFileStore } from "@/stores/fileStore";
import { useUpdateTags } from "@/hooks/useDocuments";
import Badge from "@/components/ui/Badge";
import TagEditor from "./TagEditor";
import { Spinner } from "@/components/ui/Badge";
import EmptyState from "@/components/ui/EmptyState";
import EntityFields from "./EntityFields";

/** Stable color per document category (Badge supports 5 colors). */
const CATEGORY_COLORS: Record<string, "blue" | "gray" | "green" | "red" | "purple"> = {
  "SOW CR": "blue",
  "MSA": "green",
  "Meeting Notes": "purple",
  "Proposal and Estimates": "blue",
  "Industry Insight": "green",
  "Solution Knowledge": "purple",
  "Process Workflow": "red",
  "Project Management": "blue",
  "Data Asset": "green",
  "Other": "gray",
};

interface FileTableProps {
  items: DocumentMeta[];
  total: number;
  page: number;
  totalPages: number;
  onPageChange: (p: number) => void;
  isLoading: boolean;
  devMode?: boolean;
}

function formatSize(bytes: number | null) {
  if (bytes == null) return "--";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(dateStr: string | null) {
  if (!dateStr) return "--";
  return new Date(dateStr).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

const statusColors: Record<string, "green" | "gray" | "red"> = {
  indexed: "green",
  pending: "gray",
  failed: "red",
};

const statusIcons: Record<string, string> = {
  indexed: "\u2713",
  pending: "\u23F3",
  failed: "\u2717",
};

/** Count how many enrichment steps have been completed. */
function enrichmentCount(f: DocumentMeta): number {
  let count = 0;
  if (f.short_summary) count++;
  if (f.long_summary) count++;
  if (f.extracted_entities && Object.keys(f.extracted_entities).length > 0) count++;
  if (f.client_name) count++;
  const pv = f.processing_versions ?? {};
  if (pv.graph_population) count++;
  return count;
}

function EnrichmentBadge({ file }: { file: DocumentMeta }) {
  const count = enrichmentCount(file);
  if (count === 0) return <Badge color="gray">none</Badge>;
  if (count <= 2) return <Badge color="blue">{`${count}/5`}</Badge>;
  return <Badge color="green">{`${count}/5`}</Badge>;
}

function AnonBadge({ file }: { file: DocumentMeta }) {
  const version = file.processing_versions?.anonymization;
  if (!version) return <Badge color="gray">--</Badge>;
  return <Badge color="purple">{version}</Badge>;
}

/** Expandable detail row showing enrichment metadata for a file. */
function DetailRow({ file, colSpan }: { file: DocumentMeta; colSpan: number }) {
  const entities = file.extracted_entities ?? {};
  const pv = file.processing_versions ?? {};

  return (
    <tr>
      <td colSpan={colSpan} className="bg-gray-50 px-6 py-4">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 text-sm">
          {/* Left column */}
          <div className="space-y-3">
            <div>
              <h4 className="font-medium text-gray-700 mb-1">Client Name</h4>
              <p className="text-gray-600">{file.client_name || <span className="italic text-gray-400">Not extracted</span>}</p>
            </div>

            <div>
              <h4 className="font-medium text-gray-700 mb-1">Short Summary</h4>
              <p className="text-gray-600 whitespace-pre-wrap">
                {file.short_summary || <span className="italic text-gray-400">Not generated</span>}
              </p>
            </div>

            <div>
              <h4 className="font-medium text-gray-700 mb-1">Long Summary</h4>
              <p className="text-gray-600 whitespace-pre-wrap text-xs leading-relaxed max-h-40 overflow-y-auto">
                {file.long_summary || <span className="italic text-gray-400">Not generated</span>}
              </p>
            </div>
          </div>

          {/* Right column */}
          <div className="space-y-3">
            <div>
              <h4 className="font-medium text-gray-700 mb-1">
                Extracted Entities
                {file.document_category && (
                  <span className="ml-2 text-xs font-normal text-gray-400">
                    ({file.document_category})
                  </span>
                )}
              </h4>
              <EntityFields entities={entities} />
            </div>

            <div>
              <h4 className="font-medium text-gray-700 mb-1">Processing Versions</h4>
              {Object.keys(pv).length > 0 ? (
                <div className="flex flex-wrap gap-1">
                  {Object.entries(pv).map(([step, ver]) => (
                    <span key={step} className="inline-flex items-center rounded bg-gray-200 px-2 py-0.5 text-xs text-gray-700">
                      {step}: {ver}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="text-xs italic text-gray-400">No processing recorded</p>
              )}
            </div>

            <div>
              <h4 className="font-medium text-gray-700 mb-1">Anonymization</h4>
              {pv.anonymization ? (
                <div className="space-y-1 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="inline-flex items-center rounded bg-purple-100 px-2 py-0.5 text-purple-700 font-medium">
                      {pv.anonymization}
                    </span>
                  </div>
                  {file.anonymization_stats && (
                    <div className="text-gray-600">
                      {Object.entries(file.anonymization_stats).map(([k, v]) => (
                        <span key={k} className="mr-3">{k}: {String(v)}</span>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-xs italic text-gray-400">Not anonymized</p>
              )}
            </div>
          </div>
        </div>
      </td>
    </tr>
  );
}

export default function FileTable({
  items,
  total,
  page,
  totalPages,
  onPageChange,
  isLoading,
  devMode = false,
}: FileTableProps) {
  const { selectedHashes, toggleHash, selectAll, clearSelection } = useFileStore();
  const updateTags = useUpdateTags();
  const [expandedHash, setExpandedHash] = useState<string | null>(null);

  const allSelected = items.length > 0 && items.every((f) => selectedHashes.has(f.file_hash));

  // Column count changes based on dev mode (for detail row colspan)
  const colCount = devMode ? 10 : 9;

  if (isLoading) {
    return (
      <div className="flex justify-center py-12">
        <Spinner className="h-8 w-8" />
      </div>
    );
  }

  if (items.length === 0) {
    return <EmptyState icon="folder" title="No files found" description="Upload files or adjust your search" />;
  }

  return (
    <div>
      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b bg-gray-50 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
              <th className="px-4 py-3 w-10">
                <input
                  type="checkbox"
                  checked={allSelected}
                  onChange={() =>
                    allSelected
                      ? clearSelection()
                      : selectAll(items.map((f) => f.file_hash))
                  }
                  className="rounded border-gray-300"
                />
              </th>
              <th className="px-4 py-3">Filename</th>
              <th className="px-4 py-3 w-20">Type</th>
              <th className="px-4 py-3 w-28">Category</th>
              <th className="px-4 py-3 w-24">Size</th>
              <th className="px-4 py-3 w-24">Status</th>
              {devMode && <th className="px-4 py-3 w-24">Enriched</th>}
              <th className="px-4 py-3 w-24">Anon</th>
              <th className="px-4 py-3">Tags</th>
              <th className="px-4 py-3 w-28">Uploaded</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {items.map((f) => (
              <>
                <tr
                  key={f.file_hash}
                  className={`hover:bg-gray-50 cursor-pointer ${expandedHash === f.file_hash ? "bg-blue-50" : ""}`}
                  onClick={() => setExpandedHash(expandedHash === f.file_hash ? null : f.file_hash)}
                >
                  <td className="px-4 py-3" onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      checked={selectedHashes.has(f.file_hash)}
                      onChange={() => toggleHash(f.file_hash)}
                      className="rounded border-gray-300"
                    />
                  </td>
                  <td className="px-4 py-3 font-medium text-gray-900 truncate max-w-xs">
                    <div className="flex items-center gap-1.5">
                      <svg
                        className={`h-3.5 w-3.5 text-gray-400 transition-transform flex-shrink-0 ${expandedHash === f.file_hash ? "rotate-90" : ""}`}
                        fill="none" viewBox="0 0 24 24" stroke="currentColor"
                      >
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                      </svg>
                      {f.original_filename}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-gray-500 uppercase">
                    {f.file_type ?? "--"}
                  </td>
                  <td className="px-4 py-3">
                    {f.document_category ? (
                      <Badge color={CATEGORY_COLORS[f.document_category] ?? "gray"}>
                        {f.document_category}
                      </Badge>
                    ) : (
                      <span className="text-gray-400 text-xs italic">--</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-gray-500">
                    {formatSize(f.file_size)}
                  </td>
                  <td className="px-4 py-3">
                    <Badge color={statusColors[f.status ?? ""] ?? "gray"}>
                      {statusIcons[f.status ?? ""] ?? ""} {f.status ?? "unknown"}
                    </Badge>
                  </td>
                  {devMode && (
                    <td className="px-4 py-3">
                      <EnrichmentBadge file={f} />
                    </td>
                  )}
                  <td className="px-4 py-3">
                    <AnonBadge file={f} />
                  </td>
                  <td className="px-4 py-3" onClick={(e) => e.stopPropagation()}>
                    <TagEditor
                      tags={f.tags}
                      onChange={(tags) =>
                        updateTags.mutate({ fileHash: f.file_hash, tags })
                      }
                    />
                  </td>
                  <td className="px-4 py-3 text-gray-500">
                    {formatDate(f.upload_timestamp)}
                  </td>
                </tr>
                {expandedHash === f.file_hash && (
                  <DetailRow key={`${f.file_hash}-detail`} file={f} colSpan={colCount} />
                )}
              </>
            ))}
          </tbody>
        </table>
      </div>

      {totalPages > 1 && (
        <div className="mt-4 flex items-center justify-between text-sm">
          <span className="text-gray-500">
            {total} file{total !== 1 ? "s" : ""} total
          </span>
          <div className="flex gap-2">
            <button
              disabled={page <= 1}
              onClick={() => onPageChange(page - 1)}
              className="rounded-lg border px-3 py-1.5 text-gray-600 hover:bg-gray-50
                disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Previous
            </button>
            <span className="flex items-center px-2 text-gray-600">
              Page {page} of {totalPages}
            </span>
            <button
              disabled={page >= totalPages}
              onClick={() => onPageChange(page + 1)}
              className="rounded-lg border px-3 py-1.5 text-gray-600 hover:bg-gray-50
                disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
