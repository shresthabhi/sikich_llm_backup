import { useEffect, useMemo, useState } from "react";
import {
  fetchIngestionJobs,
  fetchIngestionJobFiles,
  retryIngestionFile,
  retryIngestionJob,
  ingestionJobCsvUrl,
} from "@/api/documents";
import ReasonChip from "@/components/files/ReasonChip";
import { Spinner } from "@/components/ui/Badge";
import type {
  IngestionJob,
  IngestionFileRecord,
  UploadReasonCode,
} from "@/types/api";

type Tab = "active" | "recent" | "failed" | "skipped";

const TABS: { id: Tab; label: string }[] = [
  { id: "active", label: "Active" },
  { id: "recent", label: "Recent" },
  { id: "failed", label: "Failed" },
  { id: "skipped", label: "Skipped" },
];

function fmtDate(iso: string): string {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function JobCard({
  job,
  onOpen,
  onRetry,
  retrying,
}: {
  job: IngestionJob;
  onOpen: () => void;
  onRetry: () => void;
  retrying: boolean;
}) {
  const tone =
    job.failed > 0
      ? "border-red-200"
      : job.skipped > 0
        ? "border-amber-200"
        : "border-green-200";
  return (
    <div className={`rounded-lg border bg-white p-4 ${tone}`}>
      <div className="flex items-start justify-between gap-3">
        <button
          onClick={onOpen}
          className="text-left flex-1 min-w-0 focus:outline-none focus:ring-2 focus:ring-blue-300 rounded"
        >
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium text-gray-800 truncate">
              {job.files.length > 0
                ? job.files[0].filename + (job.total > 1 ? ` +${job.total - 1}` : "")
                : `Job ${job.job_id.slice(0, 8)}`}
            </span>
            <span
              className={`text-xs px-1.5 py-0.5 rounded-full ${
                job.status === "running"
                  ? "bg-blue-50 text-blue-700"
                  : job.status === "cancelled"
                    ? "bg-slate-100 text-slate-600"
                    : "bg-gray-100 text-gray-600"
              }`}
            >
              {job.status}
            </span>
          </div>
          <div className="mt-1 text-xs text-gray-500">{fmtDate(job.created_at)}</div>
          <div className="mt-2 flex gap-3 text-xs">
            <span className="text-green-700">{job.processed} indexed</span>
            {job.skipped > 0 && <span className="text-amber-700">{job.skipped} skipped</span>}
            {job.failed > 0 && <span className="text-red-700">{job.failed} failed</span>}
          </div>
        </button>
        <div className="flex flex-col items-end gap-1">
          {job.failed > 0 && (
            <button
              onClick={onRetry}
              disabled={retrying}
              className="min-h-[32px] px-2 text-xs font-medium rounded border border-red-200 text-red-700 hover:bg-red-50 disabled:opacity-50"
            >
              {retrying ? "Retrying…" : "Retry failed"}
            </button>
          )}
          <a
            href={ingestionJobCsvUrl(job.job_id)}
            className="min-h-[32px] px-2 text-xs text-gray-500 hover:text-gray-800 inline-flex items-center"
          >
            CSV
          </a>
        </div>
      </div>
    </div>
  );
}

function FileDetailModal({
  jobId,
  onClose,
  filter,
}: {
  jobId: string;
  onClose: () => void;
  filter?: "failed" | "skipped";
}) {
  const [files, setFiles] = useState<IngestionFileRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [retryingId, setRetryingId] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    fetchIngestionJobFiles(jobId, filter)
      .then(setFiles)
      .catch(() => setFiles([]))
      .finally(() => setLoading(false));
  };

  useEffect(load, [jobId, filter]);

  const onRetryFile = async (fileId: string) => {
    setRetryingId(fileId);
    try {
      await retryIngestionFile(jobId, fileId);
      load();
    } catch {
      /* surfaced via reload */
    } finally {
      setRetryingId(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl max-h-[80vh] overflow-hidden rounded-lg bg-white shadow-xl flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-4 py-3 border-b flex items-center justify-between">
          <span className="text-sm font-medium text-gray-800">
            Job {jobId.slice(0, 8)} — files
          </span>
          <button
            onClick={onClose}
            className="min-h-[44px] px-3 text-sm text-gray-500 hover:text-gray-800"
          >
            Close
          </button>
        </div>
        <div className="overflow-y-auto p-4 space-y-2">
          {loading && <Spinner className="h-5 w-5 text-blue-500" />}
          {!loading && files.length === 0 && (
            <p className="text-sm text-gray-400">No files in this view.</p>
          )}
          {files.map((f) => (
            <div
              key={f.file_id}
              className="rounded-md border border-gray-100 p-2.5 text-sm"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate flex-1 text-gray-700">{f.filename}</span>
                <ReasonChip
                  code={f.reason_code as UploadReasonCode}
                  label={f.reason_label}
                />
                {f.status === "failed" && f.is_retryable && f.file_hash && (
                  <button
                    onClick={() => onRetryFile(f.file_id)}
                    disabled={retryingId === f.file_id}
                    className="min-h-[28px] px-2 text-xs rounded border border-red-200 text-red-700 hover:bg-red-50 disabled:opacity-50"
                  >
                    {retryingId === f.file_id ? "…" : "Retry"}
                  </button>
                )}
              </div>
              {f.reason_detail && (
                <p className="mt-1 text-xs text-gray-500">{f.reason_detail}</p>
              )}
              {/* Honest guidance: a failed-but-not-retryable file never reached
                  storage, so the only path forward is a fresh upload. */}
              {f.status === "failed" && !f.is_retryable && (
                <p className="mt-1 text-xs text-amber-700">
                  This file can’t be retried — re-upload it from the dropzone.
                </p>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function IngestionPage() {
  const [tab, setTab] = useState<Tab>("recent");
  const [jobs, setJobs] = useState<IngestionJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [openJob, setOpenJob] = useState<string | null>(null);
  const [retryingJob, setRetryingJob] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    const status = tab === "active" ? "running" : undefined;
    fetchIngestionJobs(status, 100)
      .then(setJobs)
      .catch(() => setJobs([]))
      .finally(() => setLoading(false));
  };

  useEffect(load, [tab]);

  const visible = useMemo(() => {
    if (tab === "failed") return jobs.filter((j) => j.failed > 0);
    if (tab === "skipped") return jobs.filter((j) => j.skipped > 0);
    if (tab === "active") return jobs.filter((j) => j.status === "running");
    return jobs;
  }, [jobs, tab]);

  const onRetryJob = async (jobId: string) => {
    setRetryingJob(jobId);
    try {
      await retryIngestionJob(jobId);
      load();
    } catch {
      /* surfaced via reload */
    } finally {
      setRetryingJob(null);
    }
  };

  const detailFilter =
    tab === "failed" ? "failed" : tab === "skipped" ? "skipped" : undefined;

  return (
    <div className="mx-auto max-w-4xl px-4 py-6 sm:px-6">
      <div className="flex items-center justify-between mb-4">
        <h1 className="text-2xl font-bold text-gray-900">Ingestion</h1>
        <button
          onClick={load}
          className="min-h-[36px] px-3 text-sm rounded-lg border text-gray-600 hover:bg-gray-50"
        >
          Refresh
        </button>
      </div>

      <div className="flex gap-1 mb-4 border-b">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`px-3 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
              tab === t.id
                ? "border-blue-600 text-blue-700"
                : "border-transparent text-gray-500 hover:text-gray-800"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading && <Spinner className="h-6 w-6 text-blue-500" />}
      {!loading && visible.length === 0 && (
        <p className="text-sm text-gray-400 py-8 text-center">
          No {tab} ingestion jobs.
        </p>
      )}

      <div className="space-y-2">
        {visible.map((job) => (
          <JobCard
            key={job.job_id}
            job={job}
            onOpen={() => setOpenJob(job.job_id)}
            onRetry={() => onRetryJob(job.job_id)}
            retrying={retryingJob === job.job_id}
          />
        ))}
      </div>

      {openJob && (
        <FileDetailModal
          jobId={openJob}
          filter={detailFilter}
          onClose={() => {
            setOpenJob(null);
            load();
          }}
        />
      )}
    </div>
  );
}
