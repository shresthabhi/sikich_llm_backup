import { useState } from "react";
import { useReprocess } from "@/hooks/useDocuments";
import { useFileStore } from "@/stores/fileStore";
import type { ReprocessResult } from "@/types/api";
import Button from "@/components/ui/Button";
import Dropdown from "@/components/ui/Dropdown";
import Badge from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Badge";

const PROCESS_OPTIONS = [
  { value: "summarization",            label: "Summaries (short + long)",             version: "v2"     },
  { value: "entity_extraction",        label: "Entity Extraction + Client Name",       version: "v2"     },
  { value: "graph_population",         label: "Graph Population (structured)",         version: "v2"        },
  { value: "dynamic_graph_extraction", label: "Dynamic Graph Extraction (LLM entities)", version: "v1"             },
  { value: "chunking",                 label: "Re-chunk with SmartChunker",            version: "v2_smart_headers"  },
];

export default function ReprocessPanel() {
  const [open, setOpen] = useState(false);
  const [processName, setProcessName] = useState(PROCESS_OPTIONS[0].value);
  const [targetVersion, setTargetVersion] = useState(PROCESS_OPTIONS[0].version);
  const [result, setResult] = useState<ReprocessResult | null>(null);
  const [error, setError] = useState("");
  const selectedHashes = useFileStore((s) => s.selectedHashes);
  const reprocess = useReprocess();

  const handleSubmit = () => {
    setResult(null);
    setError("");

    const hashes = selectedHashes.size > 0 ? Array.from(selectedHashes) : null;

    reprocess.mutate(
      {
        process_name: processName,
        target_version: targetVersion,
        file_hashes: hashes,
      },
      {
        onSuccess: (data) => setResult(data),
        onError: (err) => setError(err.message),
      },
    );
  };

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      {/* Header / toggle */}
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between px-4 py-3 text-left hover:bg-gray-50"
      >
        <div className="flex items-center gap-2">
          <svg className="h-5 w-5 text-gray-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
              d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
          </svg>
          <span className="text-sm font-medium text-gray-900">Reprocess Documents</span>
        </div>
        <svg
          className={`h-4 w-4 text-gray-400 transition-transform ${open ? "rotate-180" : ""}`}
          fill="none" viewBox="0 0 24 24" stroke="currentColor"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {open && (
        <div className="border-t px-4 py-4 space-y-4">
          {/* Scope info */}
          <p className="text-xs text-gray-500">
            {selectedHashes.size > 0
              ? `Will reprocess ${selectedHashes.size} selected file(s).`
              : "No files selected — will reprocess all files missing the target version."}
          </p>

          {/* Controls row */}
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <Dropdown
                label="Process"
                options={PROCESS_OPTIONS}
                value={processName}
                onChange={(e) => {
                  const selected = PROCESS_OPTIONS.find((o) => o.value === e.target.value);
                  setProcessName(e.target.value);
                  if (selected) setTargetVersion(selected.version);
                }}
              />
            </div>
            <div className="flex-1">
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Target Version
              </label>
              <input
                type="text"
                value={targetVersion}
                onChange={(e) => setTargetVersion(e.target.value)}
                placeholder="e.g. v2_gpt4"
                className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm
                  shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
            <Button
              onClick={handleSubmit}
              disabled={reprocess.isPending || !targetVersion.trim()}
            >
              {reprocess.isPending ? (
                <span className="flex items-center gap-2">
                  <Spinner className="h-4 w-4" />
                  Running...
                </span>
              ) : (
                "Run"
              )}
            </Button>
          </div>

          {/* Error */}
          {error && (
            <div className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          )}

          {/* Results */}
          {result && (
            <div className="space-y-2 rounded-lg bg-gray-50 px-3 py-3">
              <div className="flex items-center gap-3 text-sm">
                <Badge color="green">{`${result.succeeded.length} succeeded`}</Badge>
                {result.failed.length > 0 && (
                  <Badge color="red">{`${result.failed.length} failed`}</Badge>
                )}
                <span className="text-xs text-gray-400">Job {result.job_id.slice(0, 8)}</span>
              </div>

              {result.failed.length > 0 && (
                <ul className="mt-1 space-y-1 text-xs text-red-600">
                  {result.failed.map((f, i) => (
                    <li key={i}>
                      <span className="font-mono">{f.file_hash.slice(0, 12)}...</span>{" "}
                      {f.reason}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
