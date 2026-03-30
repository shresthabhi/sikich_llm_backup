import { useEffect, useState, useRef } from "react";
import { getRunningJobs, listJobs, type Job } from "@/api/jobs";

const TYPE_LABELS: Record<string, string> = {
  extraction: "Extracting",
  anonymization: "Anonymizing",
  upload: "Uploading",
};

const STATUS_COLORS: Record<string, string> = {
  running: "text-blue-600",
  completed: "text-green-600",
  failed: "text-red-600",
};

export default function JobsIndicator() {
  const [running, setRunning] = useState<Job[]>([]);
  const [recentJobs, setRecentJobs] = useState<Job[]>([]);
  const [open, setOpen] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  // Poll for running jobs every 5s
  useEffect(() => {
    const poll = () => {
      getRunningJobs()
        .then((r) => setRunning(r.jobs))
        .catch(() => {});
    };
    poll();
    pollRef.current = setInterval(poll, 5000);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  // Load recent jobs when panel opens
  useEffect(() => {
    if (open) {
      listJobs({ limit: 10 })
        .then((r) => setRecentJobs(r.jobs))
        .catch(() => {});
    }
  }, [open]);

  // Close panel on outside click
  useEffect(() => {
    if (!open) return;
    const handler = (e: MouseEvent) => {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  const hasRunning = running.length > 0;

  return (
    <div className="relative" ref={panelRef}>
      <button
        onClick={() => setOpen((v) => !v)}
        className={`relative flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium transition-colors ${
          hasRunning
            ? "bg-blue-100 text-blue-700 ring-1 ring-blue-300"
            : "bg-gray-100 text-gray-500 hover:bg-gray-200"
        }`}
        title="View background jobs"
      >
        <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
            d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
        </svg>
        Jobs
        {hasRunning && (
          <span className="flex h-4 min-w-[16px] items-center justify-center rounded-full bg-blue-600 px-1 text-[10px] font-bold text-white">
            {running.length}
          </span>
        )}
      </button>

      {/* Dropdown panel */}
      {open && (
        <div className="absolute right-0 top-full mt-2 w-80 rounded-lg border bg-white shadow-xl z-50">
          <div className="border-b px-4 py-2">
            <h3 className="text-sm font-semibold text-gray-700">Background Jobs</h3>
          </div>

          {/* Running jobs */}
          {running.length > 0 && (
            <div className="border-b px-4 py-2">
              <p className="mb-1 text-xs font-medium text-blue-600">Running</p>
              {running.map((j) => (
                <div key={j.job_id} className="mb-2 last:mb-0">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-gray-700">
                      {TYPE_LABELS[j.job_type] || j.job_type}
                    </span>
                    <span className="text-gray-400">
                      {j.progress_current}/{j.progress_total}
                    </span>
                  </div>
                  {j.current_item && (
                    <p className="text-xs text-gray-400 truncate">{j.current_item}</p>
                  )}
                  <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-gray-200">
                    <div
                      className="h-full rounded-full bg-blue-500 transition-all duration-500"
                      style={{
                        width: `${j.progress_total > 0 ? Math.round((j.progress_current / j.progress_total) * 100) : 0}%`,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Recent jobs */}
          <div className="max-h-60 overflow-y-auto px-4 py-2">
            <p className="mb-1 text-xs font-medium text-gray-400">Recent</p>
            {recentJobs.length === 0 ? (
              <p className="text-xs text-gray-400">No jobs yet.</p>
            ) : (
              recentJobs.map((j) => (
                <div
                  key={j.job_id}
                  className="flex items-center justify-between py-1.5 text-xs border-b last:border-0"
                >
                  <div className="min-w-0 flex-1">
                    <span className="font-medium text-gray-700">
                      {TYPE_LABELS[j.job_type] || j.job_type}
                    </span>
                    <span className="ml-1.5 text-gray-400">
                      {j.items_processed} done
                      {j.items_failed > 0 && `, ${j.items_failed} failed`}
                    </span>
                  </div>
                  <span className={`shrink-0 ml-2 font-medium ${STATUS_COLORS[j.status] || "text-gray-400"}`}>
                    {j.status === "running" ? `${j.progress_current}/${j.progress_total}` : j.status}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
