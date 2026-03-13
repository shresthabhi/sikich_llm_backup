import { useState } from "react";
import { cleanupAnonymization, runAnonymization, getAnonymizationStatus } from "@/api/anonymization";
import type { CleanupResult, AnonymizationStatus, RunAnonymizationResult } from "@/types/anonymization";
import { useEffect } from "react";

export default function CleanupPanel() {
  const [status, setStatus] = useState<AnonymizationStatus | null>(null);
  const [cleanupResult, setCleanupResult] = useState<CleanupResult | null>(null);
  const [runResult, setRunResult] = useState<RunAnonymizationResult | null>(null);
  const [cleaning, setCleaning] = useState(false);
  const [running, setRunning] = useState(false);
  const [confirmCleanup, setConfirmCleanup] = useState(false);

  const loadStatus = async () => {
    try {
      setStatus(await getAnonymizationStatus());
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    loadStatus();
  }, []);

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

  const handleRunAnonymization = async () => {
    setRunning(true);
    setRunResult(null);
    try {
      const result = await runAnonymization();
      setRunResult(result);
      loadStatus();
    } catch {
      /* ignore */
    }
    setRunning(false);
  };

  return (
    <div className="space-y-6">
      {/* Status overview */}
      {status && (
        <div className="grid grid-cols-4 gap-4">
          <div className="rounded-lg border p-4 text-center">
            <div className="text-2xl font-bold text-amber-600">{status.pending_count}</div>
            <div className="text-xs text-gray-500">Pending Review</div>
          </div>
          <div className="rounded-lg border p-4 text-center">
            <div className="text-2xl font-bold text-green-600">{status.approved_count}</div>
            <div className="text-xs text-gray-500">Approved</div>
          </div>
          <div className="rounded-lg border p-4 text-center">
            <div className="text-2xl font-bold text-blue-600">{status.dnr_count}</div>
            <div className="text-xs text-gray-500">Do Not Redact</div>
          </div>
          <div className="rounded-lg border p-4 text-center">
            <div className="text-sm font-medium text-gray-700">{status.current_version || "None"}</div>
            <div className="text-xs text-gray-500">Current Version</div>
          </div>
        </div>
      )}

      {/* Run anonymization */}
      <div className="rounded-lg border p-4">
        <h3 className="mb-2 font-semibold text-gray-700">Create Anonymized Versions</h3>
        <p className="mb-3 text-sm text-gray-500">
          Run redaction on all files using the current approved names list.
          Only names with "approved" status will be used for redaction.
        </p>
        <button
          onClick={handleRunAnonymization}
          disabled={running || (status?.approved_count ?? 0) === 0}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {running ? "Running..." : "Run Anonymization"}
        </button>

        {(status?.approved_count ?? 0) === 0 && (
          <p className="mt-2 text-xs text-amber-600">
            No approved names. Approve names in the Redact Names tab first.
          </p>
        )}

        {runResult && (
          <div className="mt-3 rounded-lg bg-green-50 p-3 text-sm">
            <p className="font-medium text-green-800">
              Anonymization complete (version: {runResult.version})
            </p>
            <p className="text-green-700">
              Processed: {runResult.files_processed} | Skipped: {runResult.files_skipped} | Failed: {runResult.files_failed}
            </p>
          </div>
        )}
      </div>

      {/* Cleanup */}
      <div className="rounded-lg border border-red-200 p-4">
        <h3 className="mb-2 font-semibold text-red-700">Cleanup Old Anonymization Data</h3>
        <p className="mb-3 text-sm text-gray-500">
          Remove all existing anonymized chunks, blobs, and metadata.
          Also clears the old "knownclientnames" table. This cannot be undone.
        </p>

        {!confirmCleanup ? (
          <button
            onClick={() => setConfirmCleanup(true)}
            className="rounded-lg border border-red-300 px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50"
          >
            Cleanup...
          </button>
        ) : (
          <div className="flex items-center gap-2">
            <span className="text-sm text-red-600">Are you sure?</span>
            <button
              onClick={handleCleanup}
              disabled={cleaning}
              className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
            >
              {cleaning ? "Cleaning..." : "Confirm Cleanup"}
            </button>
            <button
              onClick={() => setConfirmCleanup(false)}
              className="rounded-lg px-3 py-2 text-sm text-gray-500 hover:bg-gray-100"
            >
              Cancel
            </button>
          </div>
        )}

        {cleanupResult && (
          <div className="mt-3 rounded-lg bg-red-50 p-3 text-sm">
            <p className="font-medium text-red-800">Cleanup complete</p>
            <ul className="mt-1 text-red-700">
              <li>Chunks deleted: {cleanupResult.chunks_deleted}</li>
              <li>Blobs deleted: {cleanupResult.blobs_deleted}</li>
              <li>Files cleaned: {cleanupResult.files_cleaned}</li>
              <li>Old table cleared: {cleanupResult.old_table_cleared ? "Yes" : "No"}</li>
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
