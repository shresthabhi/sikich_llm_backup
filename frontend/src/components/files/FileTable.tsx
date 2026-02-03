import type { DocumentMeta } from "@/types/api";
import { useFileStore } from "@/stores/fileStore";
import { useUpdateTags } from "@/hooks/useDocuments";
import Badge from "@/components/ui/Badge";
import TagEditor from "./TagEditor";
import { Spinner } from "@/components/ui/Badge";
import EmptyState from "@/components/ui/EmptyState";

interface FileTableProps {
  items: DocumentMeta[];
  total: number;
  page: number;
  totalPages: number;
  onPageChange: (p: number) => void;
  isLoading: boolean;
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

export default function FileTable({
  items,
  total,
  page,
  totalPages,
  onPageChange,
  isLoading,
}: FileTableProps) {
  const { selectedHashes, toggleHash, selectAll, clearSelection } = useFileStore();
  const updateTags = useUpdateTags();

  const allSelected = items.length > 0 && items.every((f) => selectedHashes.has(f.file_hash));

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
              <th className="px-4 py-3 w-24">Size</th>
              <th className="px-4 py-3 w-24">Status</th>
              <th className="px-4 py-3">Tags</th>
              <th className="px-4 py-3 w-28">Uploaded</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {items.map((f) => (
              <tr key={f.file_hash} className="hover:bg-gray-50">
                <td className="px-4 py-3">
                  <input
                    type="checkbox"
                    checked={selectedHashes.has(f.file_hash)}
                    onChange={() => toggleHash(f.file_hash)}
                    className="rounded border-gray-300"
                  />
                </td>
                <td className="px-4 py-3 font-medium text-gray-900 truncate max-w-xs">
                  {f.original_filename}
                </td>
                <td className="px-4 py-3 text-gray-500 uppercase">
                  {f.file_type ?? "--"}
                </td>
                <td className="px-4 py-3 text-gray-500">
                  {formatSize(f.file_size)}
                </td>
                <td className="px-4 py-3">
                  <Badge color={statusColors[f.status ?? ""] ?? "gray"}>
                    {f.status ?? "unknown"}
                  </Badge>
                </td>
                <td className="px-4 py-3">
                  <TagEditor
                    tags={f.tags}
                    onChange={(tags) =>
                      updateTags.mutate({ fileHash: f.file_hash, tags })
                    }
                  />
                </td>
                <td className="px-4 py-3 text-gray-500">
                  {formatDate(f.created_at)}
                </td>
              </tr>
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
              {page} / {totalPages}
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
