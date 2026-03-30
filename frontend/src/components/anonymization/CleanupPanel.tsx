import { useState, useEffect, useMemo, useRef, useCallback } from "react";
import Modal from "@/components/ui/Modal";
import { useToast } from "@/components/ui/Toast";
import {
  cleanupAnonymization,
  runAnonymization,
  getAnonymizationStatus,
  getAnonymizationProgress,
} from "@/api/anonymization";
import { searchDocuments } from "@/api/documents";
import type {
  CleanupResult,
  AnonymizationStatus,
  RunAnonymizationResult,
} from "@/types/anonymization";
import type { DocumentMeta } from "@/types/api";

const FILE_TYPE_COLORS: Record<string, string> = {
  pdf: "bg-red-100 text-red-700",
  docx: "bg-blue-100 text-blue-700",
  doc: "bg-blue-100 text-blue-700",
  xlsx: "bg-green-100 text-green-700",
  txt: "bg-gray-100 text-gray-700",
  csv: "bg-yellow-100 text-yellow-700",
  pptx: "bg-orange-100 text-orange-700",
};

function formatFileSize(bytes: number | null): string {
  if (bytes == null) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function CleanupPanel() {
  // ── Status ──
  const [status, setStatus] = useState<AnonymizationStatus | null>(null);

  // ── File selection ──
  const [files, setFiles] = useState<DocumentMeta[]>([]);
  const [filesLoading, setFilesLoading] = useState(true);
  const [filesError, setFilesError] = useState<string | null>(null);
  const [selectedFiles, setSelectedFiles] = useState<Set<string>>(new Set());
  const [searchQuery, setSearchQuery] = useState("");

  // ── Version ──
  const [version, setVersion] = useState("");

  // ── Run state ──
  const [running, setRunning] = useState(false);
  const [runResult, setRunResult] = useState<RunAnonymizationResult | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [runProgress, setRunProgress] = useState("");
  const [runPercent, setRunPercent] = useState(0);
  const runPollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // ── Cleanup state ──
  const [cleanupResult, setCleanupResult] = useState<CleanupResult | null>(null);
  const [cleaning, setCleaning] = useState(false);
  const [confirmCleanup, setConfirmCleanup] = useState(false);
  const { toast } = useToast();

  // ── Load status + files ──
  const loadStatus = async () => {
    try {
      setStatus(await getAnonymizationStatus());
    } catch {
      /* ignore */
    }
  };

  const loadFiles = async () => {
    setFilesLoading(true);
    setFilesError(null);
    try {
      const r = await searchDocuments({ page: 1, page_size: 100 });
      setFiles(r.items);
    } catch (err) {
      setFilesError(
        err instanceof Error ? err.message : "Failed to load files. Is the backend running?",
      );
    }
    setFilesLoading(false);
  };

  useEffect(() => {
    loadStatus();
    loadFiles();
  }, []);

  // ── Filtered files ──
  const filteredFiles = useMemo(() => {
    if (!searchQuery.trim()) return files;
    const q = searchQuery.toLowerCase();
    return files.filter(
      (f) =>
        f.original_filename.toLowerCase().includes(q) ||
        (f.file_type && f.file_type.toLowerCase().includes(q)),
    );
  }, [files, searchQuery]);

  // ── File selection helpers ──
  const toggleFile = (hash: string) => {
    const next = new Set(selectedFiles);
    if (next.has(hash)) next.delete(hash);
    else next.add(hash);
    setSelectedFiles(next);
  };

  const selectAll = () =>
    setSelectedFiles(new Set(filteredFiles.map((f) => f.file_hash)));

  const deselectAll = () => setSelectedFiles(new Set());

  // ── Run anonymization (background with polling) ──
  const stopRunPolling = useCallback(() => {
    if (runPollRef.current) {
      clearInterval(runPollRef.current);
      runPollRef.current = null;
    }
  }, []);

  useEffect(() => () => stopRunPolling(), [stopRunPolling]);

  const handleRunAnonymization = async () => {
    setRunning(true);
    setRunResult(null);
    setRunError(null);
    setRunProgress("Starting anonymization...");
    try {
      const hashes = selectedFiles.size > 0 ? [...selectedFiles] : undefined;
      await runAnonymization(hashes, version || undefined);

      // Poll for progress
      runPollRef.current = setInterval(async () => {
        try {
          const progress = await getAnonymizationProgress();
          const pStatus = progress.status as string;
          const current = (progress.current as number) || 0;
          const total = (progress.total as number) || 0;
          const filename = (progress.current_filename as string) || "";
          const processed = (progress.processed as number) || 0;

          if (pStatus === "running") {
            setRunPercent(total > 0 ? Math.round((current / total) * 100) : 0);
            setRunProgress(
              `Anonymizing file ${current}/${total}${filename ? `: ${filename}` : ""}... (${processed} done)`,
            );
          } else if (pStatus === "completed") {
            setRunPercent(100);
            stopRunPolling();
            setRunProgress("");
            setRunResult({
              version: (progress.version as string) || "",
              files_processed: (progress.processed as number) || 0,
              files_skipped: (progress.skipped as number) || 0,
              files_failed: (progress.failed as number) || 0,
              details: [],
            });
            setRunning(false);
            loadStatus();
            loadFiles();
          } else if (pStatus === "failed") {
            stopRunPolling();
            setRunError((progress.error as string) || "Anonymization failed");
            setRunProgress("");
            setRunning(false);
          }
        } catch {
          // Poll failed — keep trying
        }
      }, 3000);
    } catch (err) {
      setRunError(err instanceof Error ? err.message : "Anonymization failed");
      setRunning(false);
      setRunProgress("");
    }
  };

  // ── Cleanup ──
  const handleCleanup = async () => {
    setCleaning(true);
    setCleanupResult(null);
    try {
      const result = await cleanupAnonymization();
      setCleanupResult(result);
      setConfirmCleanup(false);
      loadStatus();
    } catch {
      /* ignore */
    }
    setCleaning(false);
  };

  return (
    <div className="space-y-6">
      {/* Status overview */}
      {status && (
        <div className="grid grid-cols-4 gap-4">
          <div className="rounded-lg border p-4 text-center">
            <div className="text-2xl font-bold text-amber-600">
              {status.pending_count}
            </div>
            <div className="text-xs text-gray-500">Pending Review</div>
          </div>
          <div className="rounded-lg border p-4 text-center">
            <div className="text-2xl font-bold text-green-600">
              {status.approved_count}
            </div>
            <div className="text-xs text-gray-500">Approved</div>
          </div>
          <div className="rounded-lg border p-4 text-center">
            <div className="text-2xl font-bold text-blue-600">
              {status.dnr_count}
            </div>
            <div className="text-xs text-gray-500">Do Not Redact</div>
          </div>
          <div className="rounded-lg border p-4 text-center">
            <div className="text-sm font-medium text-gray-700">
              {status.current_version || "None"}
            </div>
            <div className="text-xs text-gray-500">Current Version</div>
          </div>
        </div>
      )}

      {/* ── Run Anonymization ── */}
      <div className="rounded-lg border p-4">
        <h3 className="mb-2 font-semibold text-gray-700">
          Run Anonymization
        </h3>
        <p className="mb-3 text-sm text-gray-500">
          Select documents to anonymize and provide a version label.
          Only approved names will be used for redaction.
        </p>

        {(status?.approved_count ?? 0) === 0 && (
          <p className="mb-3 text-xs text-amber-600">
            No approved names. Approve names in the Pending Approval tab
            first.
          </p>
        )}

        {/* Version input */}
        <div className="mb-4">
          <label className="mb-1 block text-xs font-medium text-gray-600">
            Version Label
          </label>
          <input
            type="text"
            value={version}
            onChange={(e) => setVersion(e.target.value)}
            placeholder="e.g. v1.0, batch_march_2026 (auto-generated if empty)"
            className="w-full max-w-md rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>

        {/* File selection */}
        <div className="mb-4">
          <label className="mb-1 block text-xs font-medium text-gray-600">
            Select Documents{" "}
            <span className="font-normal text-gray-400">
              (none selected = all documents)
            </span>
          </label>

          {filesLoading ? (
            <p className="py-4 text-sm text-gray-400">Loading files...</p>
          ) : filesError ? (
            <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {filesError}
            </div>
          ) : files.length === 0 ? (
            <p className="py-4 text-sm text-gray-400">
              No files found. Make sure the backend is running and documents are uploaded.
            </p>
          ) : (
            <>
              <div className="mb-2 flex items-center gap-2">
                <input
                  type="text"
                  placeholder="Filter files..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="flex-1 rounded-lg border border-gray-300 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
                />
                <button
                  onClick={selectAll}
                  className="whitespace-nowrap rounded px-2 py-1.5 text-xs font-medium text-blue-600 hover:bg-blue-50"
                >
                  Select All
                </button>
                <button
                  onClick={deselectAll}
                  className="whitespace-nowrap rounded px-2 py-1.5 text-xs font-medium text-gray-500 hover:bg-gray-50"
                >
                  Deselect All
                </button>
              </div>

              <div className="max-h-48 overflow-y-auto rounded-lg border divide-y">
                {filteredFiles.length === 0 ? (
                  <div className="px-4 py-3 text-sm text-gray-400">
                    {searchQuery
                      ? `No files match "${searchQuery}"`
                      : "No files uploaded yet."}
                  </div>
                ) : (
                  filteredFiles.map((f) => {
                    const ext = (f.file_type ?? "")
                      .toLowerCase()
                      .replace(".", "");
                    const badgeColor =
                      FILE_TYPE_COLORS[ext] ?? "bg-gray-100 text-gray-600";
                    return (
                      <label
                        key={f.file_hash}
                        className="flex cursor-pointer items-center gap-2 px-3 py-2 text-sm hover:bg-gray-50"
                      >
                        <input
                          type="checkbox"
                          checked={selectedFiles.has(f.file_hash)}
                          onChange={() => toggleFile(f.file_hash)}
                          className="h-4 w-4 rounded border-gray-300"
                        />
                        <span className="min-w-0 flex-1 truncate">
                          {f.original_filename}
                        </span>
                        <span
                          className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${badgeColor}`}
                        >
                          {ext || "?"}
                        </span>
                        <span className="shrink-0 text-xs text-gray-400">
                          {formatFileSize(f.file_size)}
                        </span>
                        {f.processing_versions?.anonymization ? (
                          <span className="shrink-0 rounded-full bg-purple-100 px-2 py-0.5 text-xs font-medium text-purple-700">
                            {f.processing_versions.anonymization}
                          </span>
                        ) : (
                          <span className="shrink-0 rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-400">
                            not anon
                          </span>
                        )}
                      </label>
                    );
                  })
                )}
              </div>

              <div className="mt-1 text-xs text-gray-400">
                {selectedFiles.size > 0
                  ? `${selectedFiles.size} of ${files.length} file(s) selected`
                  : `All ${files.length} files will be processed`}
              </div>
            </>
          )}
        </div>

        {/* Run button */}
        <button
          onClick={handleRunAnonymization}
          disabled={running || (status?.approved_count ?? 0) === 0}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {running ? (
            <span className="flex items-center gap-2">
              <svg
                className="h-4 w-4 animate-spin"
                viewBox="0 0 24 24"
                fill="none"
              >
                <circle
                  className="opacity-25"
                  cx="12"
                  cy="12"
                  r="10"
                  stroke="currentColor"
                  strokeWidth="4"
                />
                <path
                  className="opacity-75"
                  fill="currentColor"
                  d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
                />
              </svg>
              Running Anonymization...
            </span>
          ) : selectedFiles.size > 0 ? (
            `Run Anonymization on ${selectedFiles.size} file(s)`
          ) : (
            "Run Anonymization on All Files"
          )}
        </button>

        {runProgress && (
          <div className="mt-2">
            <p className="text-xs text-gray-500">{runProgress}</p>
            <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-gray-200">
              <div
                className="h-full rounded-full bg-blue-500 transition-all duration-500"
                style={{ width: `${Math.max(runPercent, 2)}%` }}
              />
            </div>
          </div>
        )}

        {runError && (
          <p className="mt-2 text-xs text-red-600">{runError}</p>
        )}

        {runResult && (
          <div className="mt-3 rounded-lg bg-green-50 p-3 text-sm">
            <p className="font-medium text-green-800">
              Anonymization complete (version: {runResult.version})
            </p>
            <p className="text-green-700">
              Processed: {runResult.files_processed} | Skipped:{" "}
              {runResult.files_skipped} | Failed: {runResult.files_failed}
            </p>
          </div>
        )}
      </div>

      {/* ── Cleanup ── */}
      <div className="rounded-lg border border-red-200 p-4">
        <h3 className="mb-2 font-semibold text-red-700">
          Cleanup Anonymization Data
        </h3>
        <p className="mb-3 text-sm text-gray-500">
          Remove all anonymized chunks, blobs, metadata, redact names,
          and DNR names. Full reset. This cannot be undone.
        </p>

        <button
          onClick={() => setConfirmCleanup(true)}
          className="rounded-lg border border-red-300 px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50"
        >
          Cleanup...
        </button>

        <Modal open={confirmCleanup} onClose={() => setConfirmCleanup(false)} title="Confirm Full Cleanup">
          <div className="space-y-3">
            <p className="text-sm text-gray-600">
              This will permanently delete:
            </p>
            <ul className="text-sm text-red-700 list-disc pl-5 space-y-1">
              <li>All anonymized chunks from search index</li>
              <li>All anonymized blobs from storage</li>
              <li>All anonymization metadata on files</li>
              <li>All names in the redact list</li>
              <li>All names in the DNR list</li>
            </ul>
            <p className="text-sm font-medium text-red-700">
              This cannot be undone.
            </p>
            <div className="flex justify-end gap-2 pt-2">
              <button onClick={() => setConfirmCleanup(false)} className="rounded-lg px-4 py-2 text-sm text-gray-600 hover:bg-gray-100">
                Cancel
              </button>
              <button
                onClick={async () => {
                  setConfirmCleanup(false);
                  await handleCleanup();
                  toast("success", "Cleanup complete");
                }}
                disabled={cleaning}
                className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
              >
                {cleaning ? "Cleaning..." : "Confirm Cleanup"}
              </button>
            </div>
          </div>
        </Modal>

        {cleanupResult && (
          <div className="mt-3 rounded-lg bg-red-50 p-3 text-sm">
            <p className="font-medium text-red-800">Cleanup complete</p>
            <ul className="mt-1 text-red-700">
              <li>Chunks deleted: {cleanupResult.chunks_deleted}</li>
              <li>Blobs deleted: {cleanupResult.blobs_deleted}</li>
              <li>Files cleaned: {cleanupResult.files_cleaned}</li>
              <li>
                Old table cleared:{" "}
                {cleanupResult.old_table_cleared ? "Yes" : "No"}
              </li>
              <li>
                Redact names cleared:{" "}
                {cleanupResult.redact_table_cleared ? "Yes" : "No"}
              </li>
              <li>
                DNR names cleared:{" "}
                {cleanupResult.dnr_table_cleared ? "Yes" : "No"}
              </li>
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
