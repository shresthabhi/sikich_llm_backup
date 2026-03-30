import { useEffect, useState, useMemo, useRef, useCallback } from "react";
import {
  extractCandidates,
  approveRedactNames,
  addDnrName,
  deleteRedactName,
  runAnonymization,
  getExtractionProgress,
} from "@/api/anonymization";
import { searchDocuments } from "@/api/documents";
import type { DocumentMeta } from "@/types/api";
import type { CandidateInfo, RunAnonymizationResult } from "@/types/anonymization";

type Phase = "select" | "extract" | "approve" | "anonymize";

function formatFileSize(bytes: number | null): string {
  if (bytes == null) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const FILE_TYPE_COLORS: Record<string, string> = {
  pdf: "bg-red-100 text-red-700",
  docx: "bg-blue-100 text-blue-700",
  doc: "bg-blue-100 text-blue-700",
  xlsx: "bg-green-100 text-green-700",
  xls: "bg-green-100 text-green-700",
  txt: "bg-gray-100 text-gray-700",
  csv: "bg-yellow-100 text-yellow-700",
};

export default function CandidateExtractor() {
  // ── File selection state ──
  const [files, setFiles] = useState<DocumentMeta[]>([]);
  const [filesLoading, setFilesLoading] = useState(true);
  const [filesError, setFilesError] = useState<string | null>(null);
  const [selectedFiles, setSelectedFiles] = useState<Set<string>>(new Set());
  const [searchQuery, setSearchQuery] = useState("");

  // ── Extraction state ──
  const [candidates, setCandidates] = useState<CandidateInfo[]>([]);
  const [extracting, setExtracting] = useState(false);
  const [extractProgress, setExtractProgress] = useState("");
  const [forceExtract, setForceExtract] = useState(false);

  // ── Approval state ──
  const [selectedCandidates, setSelectedCandidates] = useState<Set<string>>(new Set());
  const [approvedNames, setApprovedNames] = useState<string[]>([]);
  const [dnrNames, setDnrNames] = useState<string[]>([]);
  const [approving, setApproving] = useState(false);

  // ── Group collapse state ──
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(new Set());

  // ── Progress tracking ──
  const [extractPercent, setExtractPercent] = useState(0);

  // ── Anonymization state ──
  const [anonymizing, setAnonymizing] = useState(false);
  const [anonResult, setAnonResult] = useState<RunAnonymizationResult | null>(null);
  const [anonError, setAnonError] = useState<string | null>(null);

  // ── Current phase ──
  const [phase, setPhase] = useState<Phase>("select");

  // ── Load files ──
  useEffect(() => {
    setFilesLoading(true);
    setFilesError(null);
    searchDocuments({ page: 1, page_size: 100 })
      .then((r) => {
        setFiles(r.items);
        setFilesLoading(false);
      })
      .catch((err) => {
        setFilesError(
          err instanceof Error ? err.message : "Failed to load files. Is the backend running?",
        );
        setFilesLoading(false);
      });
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

  // ── Helpers ──
  const toggleFile = (hash: string) => {
    const next = new Set(selectedFiles);
    if (next.has(hash)) next.delete(hash);
    else next.add(hash);
    setSelectedFiles(next);
  };

  const selectAll = () => {
    setSelectedFiles(new Set(filteredFiles.map((f) => f.file_hash)));
  };

  const deselectAll = () => {
    setSelectedFiles(new Set());
  };

  const toggleCandidate = (name: string) => {
    const next = new Set(selectedCandidates);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    setSelectedCandidates(next);
  };

  const toggleGroupCollapse = (label: string) => {
    setCollapsedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(label)) next.delete(label);
      else next.add(label);
      return next;
    });
  };

  const toggleGroupSelect = (groupNames: string[]) => {
    setSelectedCandidates((prev) => {
      const next = new Set(prev);
      const allSelected = groupNames.every((n) => next.has(n));
      if (allSelected) {
        groupNames.forEach((n) => next.delete(n));
      } else {
        groupNames.forEach((n) => next.add(n));
      }
      return next;
    });
  };

  // ── Extract (background with polling) ──
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  // Clean up polling on unmount
  useEffect(() => () => stopPolling(), [stopPolling]);

  const handleExtract = async () => {
    if (selectedFiles.size === 0) return;
    setExtracting(true);
    setCandidates([]);
    setApprovedNames([]);
    setDnrNames([]);
    setAnonResult(null);
    setAnonError(null);
    setExtractProgress(`Starting extraction for ${selectedFiles.size} file(s)...`);

    try {
      // This returns immediately — extraction runs in background
      await extractCandidates([...selectedFiles], forceExtract);

      // Poll for progress every 3 seconds
      pollRef.current = setInterval(async () => {
        try {
          const progress = await getExtractionProgress();
          const status = progress.status as string;
          const current = (progress.current as number) || 0;
          const total = (progress.total as number) || selectedFiles.size;
          const filename = (progress.current_filename as string) || "";
          const totalCandidates = (progress.total_candidates as number) || 0;

          if (status === "running") {
            setExtractPercent(total > 0 ? Math.round((current / total) * 100) : 0);
            setExtractProgress(
              `Processing file ${current}/${total}${filename ? `: ${filename}` : ""}... (${totalCandidates} candidates so far)`,
            );
          } else if (status === "completed") {
            setExtractPercent(100);
            stopPolling();
            const candidates = (progress.candidates ?? []) as CandidateInfo[];
            setCandidates(candidates);
            setSelectedCandidates(new Set(candidates.map((c: CandidateInfo) => c.name)));
            setExtractProgress(
              `Found ${totalCandidates} candidate name(s) across ${total} file(s)`,
            );
            setPhase("approve");
            setExtracting(false);
            // Reload files to pick up entities_extracted tags
            searchDocuments({ page: 1, page_size: 100 })
              .then((r) => setFiles(r.items))
              .catch(() => {});
          } else if (status === "failed") {
            stopPolling();
            setExtractProgress(
              `Extraction failed: ${(progress.error as string) || "Unknown error"}`,
            );
            setExtracting(false);
          }
        } catch {
          // Poll failed (maybe server restarting) — keep trying
        }
      }, 3000);
    } catch (err) {
      setExtractProgress(
        `Extraction failed: ${err instanceof Error ? err.message : "Unknown error"}`,
      );
      setExtracting(false);
    }
  };

  // ── Approve selected ──
  const handleApproveSelected = async () => {
    if (selectedCandidates.size === 0) return;
    setApproving(true);
    try {
      const result = await approveRedactNames([...selectedCandidates]);
      setApprovedNames((prev) => [...prev, ...result.approved]);
      setCandidates((prev) => prev.filter((c) => !selectedCandidates.has(c.name)));
      setSelectedCandidates(new Set());
    } catch {
      /* toast could go here */
    }
    setApproving(false);
  };

  // ── DNR ──
  const handleDnr = async (name: string) => {
    try {
      await addDnrName(name, "Rejected during extraction review");
      setDnrNames((prev) => [...prev, name]);
      setCandidates((prev) => prev.filter((c) => c.name !== name));
      setSelectedCandidates((prev) => {
        const next = new Set(prev);
        next.delete(name);
        return next;
      });
    } catch {
      /* toast could go here */
    }
  };

  // ── Delete false positive ──
  const handleDelete = async (name: string) => {
    try {
      await deleteRedactName(name);
      setCandidates((prev) => prev.filter((c) => c.name !== name));
      setSelectedCandidates((prev) => {
        const next = new Set(prev);
        next.delete(name);
        return next;
      });
    } catch {
      /* toast could go here */
    }
  };

  // ── Run anonymization ──
  const handleRunAnonymization = async () => {
    setAnonymizing(true);
    setAnonError(null);
    setAnonResult(null);
    try {
      const result = await runAnonymization([...selectedFiles]);
      setAnonResult(result);
      setPhase("anonymize");
    } catch (err) {
      setAnonError(err instanceof Error ? err.message : "Anonymization failed");
    }
    setAnonymizing(false);
  };

  // ── Reset pipeline ──
  const handleReset = () => {
    setPhase("select");
    setSelectedFiles(new Set());
    setCandidates([]);
    setSelectedCandidates(new Set());
    setApprovedNames([]);
    setDnrNames([]);
    setExtractProgress("");
    setAnonResult(null);
    setAnonError(null);
  };

  const canProceedToAnonymize = approvedNames.length > 0 && candidates.length === 0;

  return (
    <div className="space-y-6">
      {/* ── Phase indicator ── */}
      <div className="flex items-center gap-2 text-xs text-gray-400">
        {(["select", "approve", "anonymize"] as const).map((p, i) => (
          <span key={p} className="flex items-center gap-1">
            {i > 0 && <span className="mx-1">&rarr;</span>}
            <span
              className={`rounded-full px-2.5 py-0.5 font-medium ${
                phase === p || (p === "select" && phase === "extract")
                  ? "bg-blue-100 text-blue-700"
                  : phase === "anonymize" && p !== "anonymize"
                    ? "bg-green-100 text-green-700"
                    : "bg-gray-100 text-gray-500"
              }`}
            >
              {p === "select"
                ? "1. Select Files"
                : p === "approve"
                  ? "2. Review Names"
                  : "3. Anonymize"}
            </span>
          </span>
        ))}
        {phase !== "select" && (
          <button
            onClick={handleReset}
            className="ml-auto text-xs text-gray-400 hover:text-gray-600"
          >
            Start Over
          </button>
        )}
      </div>

      {/* ── Step 1: File Selection ── */}
      <div>
        <h3 className="mb-2 text-sm font-semibold text-gray-700">
          Select files to extract names from
        </h3>

        {filesLoading ? (
          <div className="flex items-center gap-2 py-8 text-sm text-gray-500">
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
            Loading files...
          </div>
        ) : filesError ? (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {filesError}
            <button
              onClick={() => {
                setFilesLoading(true);
                setFilesError(null);
                searchDocuments({ page: 1, page_size: 100 })
                  .then((r) => {
                    setFiles(r.items);
                    setFilesLoading(false);
                  })
                  .catch((err) => {
                    setFilesError(
                      err instanceof Error
                        ? err.message
                        : "Failed to load files.",
                    );
                    setFilesLoading(false);
                  });
              }}
              className="ml-2 underline hover:no-underline"
            >
              Retry
            </button>
          </div>
        ) : files.length === 0 ? (
          <div className="rounded-lg border border-gray-200 bg-gray-50 px-4 py-6 text-center text-sm text-gray-500">
            No files uploaded yet. Upload documents first, then return here to extract names.
          </div>
        ) : (
          <>
            {/* Search + bulk actions */}
            <div className="mb-2 flex items-center gap-2">
              <input
                type="text"
                placeholder="Search files..."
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

            {/* File list */}
            <div className="max-h-56 overflow-y-auto rounded-lg border divide-y">
              {filteredFiles.length === 0 ? (
                <div className="px-4 py-3 text-sm text-gray-400">
                  No files match &ldquo;{searchQuery}&rdquo;
                </div>
              ) : (
                filteredFiles.map((f) => {
                  const ext = (f.file_type ?? "").toLowerCase().replace(".", "");
                  const badgeColor = FILE_TYPE_COLORS[ext] ?? "bg-gray-100 text-gray-600";
                  const isExtracted = !!f.processing_versions?.entities_extracted;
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
                      <span className="min-w-0 flex-1 truncate">{f.original_filename}</span>
                      <span
                        className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${badgeColor}`}
                      >
                        {ext || "?"}
                      </span>
                      <span className="shrink-0 text-xs text-gray-400">
                        {formatFileSize(f.file_size)}
                      </span>
                      {isExtracted && (
                        <span className="shrink-0 rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-700" title="Entities already extracted">
                          extracted
                        </span>
                      )}
                    </label>
                  );
                })
              )}
            </div>

            {/* Selected count */}
            <div className="mt-1 text-xs text-gray-400">
              {selectedFiles.size} of {files.length} file(s) selected
            </div>
          </>
        )}

        {/* Re-extract toggle + Extract button */}
        <div className="mt-3 flex items-center gap-4">
          <button
            onClick={() => {
              setPhase("extract");
              handleExtract();
            }}
            disabled={selectedFiles.size === 0 || extracting || filesLoading}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {extracting ? (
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
                Extracting...
              </span>
            ) : (
              `Extract Names from ${selectedFiles.size} file(s)`
            )}
          </button>

          <label className="flex items-center gap-1.5 text-xs text-gray-500">
            <input
              type="checkbox"
              checked={forceExtract}
              onChange={(e) => setForceExtract(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-gray-300"
            />
            Re-extract (include already approved names)
          </label>
        </div>

        {extractProgress && (
          <div className="mt-2">
            <p className="text-xs text-gray-500">{extractProgress}</p>
            {extracting && (
              <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-gray-200">
                <div
                  className="h-full rounded-full bg-blue-500 transition-all duration-500"
                  style={{ width: `${Math.max(extractPercent, 2)}%` }}
                />
              </div>
            )}
          </div>
        )}
      </div>

      {/* ── Step 2: Review & Approve Names ── */}
      {phase !== "select" && (
        <div>
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-gray-700">
              Review Discovered Names
            </h3>
            {selectedCandidates.size > 0 && (
              <button
                onClick={handleApproveSelected}
                disabled={approving}
                className="rounded-lg bg-green-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-green-700 disabled:opacity-50"
              >
                {approving
                  ? "Approving..."
                  : `Approve Selected (${selectedCandidates.size})`}
              </button>
            )}
          </div>

          {/* Summary badges */}
          {(approvedNames.length > 0 || dnrNames.length > 0) && (
            <div className="mb-2 flex gap-2">
              {approvedNames.length > 0 && (
                <span className="rounded-full bg-green-100 px-2.5 py-0.5 text-xs font-medium text-green-700">
                  {approvedNames.length} approved
                </span>
              )}
              {dnrNames.length > 0 && (
                <span className="rounded-full bg-gray-100 px-2.5 py-0.5 text-xs font-medium text-gray-600">
                  {dnrNames.length} protected (DNR)
                </span>
              )}
            </div>
          )}

          {candidates.length === 0 && !extracting ? (
            <p className="text-sm text-gray-500">
              {approvedNames.length > 0
                ? "All candidates reviewed."
                : "No new candidates found. Names may already be in your lists."}
            </p>
          ) : (() => {
            const labelColors: Record<string, string> = {
              ORG: "bg-purple-100 text-purple-700",
              PERSON: "bg-blue-100 text-blue-700",
              EMAIL: "bg-teal-100 text-teal-700",
              PHONE: "bg-orange-100 text-orange-700",
              DATE: "bg-pink-100 text-pink-700",
              ADDRESS: "bg-indigo-100 text-indigo-700",
              MONEY: "bg-green-100 text-green-700",
              PERCENTAGE: "bg-yellow-100 text-yellow-700",
            };
            const grouped = candidates.reduce<Record<string, typeof candidates>>(
              (acc, c) => {
                const label = c.entity_label || "OTHER";
                if (!acc[label]) acc[label] = [];
                acc[label].push(c);
                return acc;
              },
              {},
            );
            const labelOrder = ["ORG", "PERSON", "EMAIL", "PHONE", "DATE", "ADDRESS", "MONEY", "PERCENTAGE", "OTHER"];
            const sortedLabels = Object.keys(grouped).sort(
              (a, b) => (labelOrder.indexOf(a) === -1 ? 99 : labelOrder.indexOf(a))
                       - (labelOrder.indexOf(b) === -1 ? 99 : labelOrder.indexOf(b)),
            );

            return (
              <div className="space-y-3">
                {sortedLabels.map((label) => {
                  const items = grouped[label];
                  const badgeColor = labelColors[label] ?? "bg-gray-100 text-gray-600";
                  const isCollapsed = collapsedGroups.has(label);
                  const groupNames = items.map((c) => c.name);
                  const allSelected = groupNames.every((n) => selectedCandidates.has(n));
                  const someSelected = groupNames.some((n) => selectedCandidates.has(n));
                  return (
                    <div key={label}>
                      <div className="mb-1 flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={allSelected}
                          ref={(el) => {
                            if (el) el.indeterminate = someSelected && !allSelected;
                          }}
                          onChange={() => toggleGroupSelect(groupNames)}
                          className="h-4 w-4 rounded border-gray-300"
                          title={`Select all ${label}`}
                        />
                        <button
                          onClick={() => toggleGroupCollapse(label)}
                          className="flex items-center gap-1.5 text-left"
                        >
                          <span className="text-xs text-gray-400">
                            {isCollapsed ? "\u25B6" : "\u25BC"}
                          </span>
                          <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${badgeColor}`}>
                            {label}
                          </span>
                          <span className="text-xs text-gray-400">({items.length})</span>
                        </button>
                      </div>
                      {!isCollapsed && (
                        <div className="divide-y rounded-lg border">
                          {items.map((c) => (
                            <div
                              key={c.name}
                              className="flex items-center gap-3 px-4 py-2.5 text-sm"
                            >
                              <input
                                type="checkbox"
                                checked={selectedCandidates.has(c.name)}
                                onChange={() => toggleCandidate(c.name)}
                                className="h-4 w-4 rounded border-gray-300"
                              />
                              <span className="flex-1 font-medium">{c.name}</span>
                              <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
                                {c.source_type}
                              </span>
                              <span className="text-xs text-gray-400">
                                {c.source_file_hashes.length} file(s)
                              </span>
                              <button
                                onClick={() => handleDnr(c.name)}
                                className="text-xs text-gray-400 hover:text-blue-600"
                                title="Move to Do Not Redact"
                              >
                                DNR
                              </button>
                              <button
                                onClick={() => handleDelete(c.name)}
                                className="text-xs text-gray-400 hover:text-red-600"
                                title="Remove false positive"
                              >
                                Delete
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            );
          })()}

          {/* Proceed to anonymize */}
          {canProceedToAnonymize && (
            <div className="mt-4 rounded-lg border border-green-200 bg-green-50 p-4">
              <p className="mb-3 text-sm text-green-800">
                {approvedNames.length} name(s) approved for redaction.
                Ready to anonymize the {selectedFiles.size} selected file(s).
              </p>
              <button
                onClick={handleRunAnonymization}
                disabled={anonymizing}
                className="rounded-lg bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50"
              >
                {anonymizing ? (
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
                ) : (
                  `Run Anonymization on ${selectedFiles.size} file(s)`
                )}
              </button>
              {anonError && (
                <p className="mt-2 text-xs text-red-600">{anonError}</p>
              )}
            </div>
          )}
        </div>
      )}

      {/* ── Step 3: Anonymization Results ── */}
      {anonResult && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 p-4">
          <h3 className="mb-2 text-sm font-semibold text-blue-800">
            Anonymization Complete
          </h3>
          <div className="grid grid-cols-3 gap-3 text-center text-sm">
            <div>
              <div className="text-lg font-bold text-green-700">
                {anonResult.files_processed}
              </div>
              <div className="text-xs text-gray-500">Processed</div>
            </div>
            <div>
              <div className="text-lg font-bold text-yellow-600">
                {anonResult.files_skipped}
              </div>
              <div className="text-xs text-gray-500">Skipped</div>
            </div>
            <div>
              <div className="text-lg font-bold text-red-600">
                {anonResult.files_failed}
              </div>
              <div className="text-xs text-gray-500">Failed</div>
            </div>
          </div>
          <p className="mt-2 text-xs text-gray-500">
            Version: {anonResult.version}
          </p>
          <button
            onClick={handleReset}
            className="mt-3 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            Start New Pipeline
          </button>
        </div>
      )}
    </div>
  );
}
