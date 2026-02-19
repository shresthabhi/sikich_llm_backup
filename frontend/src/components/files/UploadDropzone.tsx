import { useState, useRef, type DragEvent } from "react";
import Button from "@/components/ui/Button";
import TagEditor from "./TagEditor";
import { Spinner } from "@/components/ui/Badge";
import { useUploadStream } from "@/hooks/useDocuments";
import { useFileStore } from "@/stores/fileStore";
import type { UploadSessionState, UploadFileState } from "@/types/api";

// ── UploadProgressPanel ─────────────────────────────────────────────────────

const STEP_LABELS: Record<string, string> = {
  hash: "Hash",
  extract: "Extract",
  upload: "Storage",
  chunk: "Chunk",
  summary: "Summary",
  entities: "Entities",
  graph: "Graph",
};

function StepPip({ state }: { state: "pending" | "active" | "done" }) {
  if (state === "done") return <span className="text-green-500">✓</span>;
  if (state === "active") return <Spinner className="h-3 w-3 text-blue-500 inline" />;
  return <span className="text-gray-300">○</span>;
}

function FileRow({ file }: { file: UploadFileState }) {
  const isActive = file.stage === "active";
  const isDone = file.stage === "done";
  const isSkipped = file.stage === "skipped";
  const isFailed = file.stage === "failed";
  const isQueued = file.stage === "queued";

  return (
    <li className="py-1.5 border-b border-gray-100 last:border-0">
      <div className="flex items-center gap-2 text-sm">
        {/* Status icon */}
        <span className="w-4 flex-shrink-0 text-center">
          {isDone && <span className="text-green-500">✓</span>}
          {isActive && <Spinner className="h-3.5 w-3.5 text-blue-500" />}
          {isQueued && <span className="text-gray-300">○</span>}
          {isSkipped && <span className="text-gray-400">–</span>}
          {isFailed && <span className="text-red-500">✗</span>}
        </span>

        {/* Filename */}
        <span
          className={`flex-1 truncate ${
            isDone
              ? "text-gray-700"
              : isActive
                ? "text-blue-700 font-medium"
                : isSkipped
                  ? "text-gray-400"
                  : isFailed
                    ? "text-red-600"
                    : "text-gray-400"
          }`}
        >
          {file.name}
        </span>

        {/* Right-side label */}
        <span className="flex-shrink-0 text-xs text-gray-500">
          {isDone && file.chunks !== undefined && `${file.chunks} chunks`}
          {isQueued && "Queued"}
          {isSkipped && <span className="text-gray-400">Duplicate</span>}
          {isFailed && (
            <span className="text-red-500 truncate max-w-[120px]" title={file.error}>
              {file.error ? file.error.slice(0, 40) : "Failed"}
            </span>
          )}
        </span>
      </div>

      {/* Step pills for active file */}
      {isActive && file.steps.length > 0 && (
        <div className="mt-1 ml-6 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-gray-500">
          {file.steps.map((s) => (
            <span key={s.id} className="flex items-center gap-0.5">
              <StepPip state={s.state} />
              <span className={s.state === "active" ? "text-blue-600" : ""}>
                {STEP_LABELS[s.id] ?? s.id}
                {s.state === "active" ? "..." : ""}
              </span>
            </span>
          ))}
        </div>
      )}

      {/* Output preview for last done step in active file */}
      {isActive && file.steps.length > 0 && (() => {
        const lastDone = [...file.steps].reverse().find((s) => s.state === "done" && s.output);
        return lastDone ? (
          <p className="mt-0.5 ml-6 text-xs text-gray-400 truncate">{lastDone.output}</p>
        ) : null;
      })()}
    </li>
  );
}

function UploadProgressPanel({
  session,
  onClose,
}: {
  session: UploadSessionState;
  onClose: () => void;
}) {
  const completed = session.files.filter(
    (f) => f.stage === "done" || f.stage === "skipped" || f.stage === "failed",
  ).length;
  const progressPct = session.total > 0 ? Math.round((completed / session.total) * 100) : 0;

  return (
    <div className="rounded-lg border bg-white overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 bg-gray-50 border-b">
        <div className="flex items-center justify-between mb-1.5">
          <span className="text-sm font-medium text-gray-800">
            {session.done ? "Upload complete" : `Uploading ${session.total} file${session.total !== 1 ? "s" : ""}`}
          </span>
          <span className="text-xs text-gray-500">
            {completed} / {session.total}
          </span>
        </div>
        {/* Progress bar */}
        <div className="h-1.5 rounded-full bg-gray-200 overflow-hidden">
          <div
            className={`h-full rounded-full transition-all duration-300 ${session.done ? "bg-green-500" : "bg-blue-500"}`}
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </div>

      {/* File list */}
      <ul className="max-h-64 overflow-y-auto px-4 divide-y divide-gray-100">
        {session.files.map((f) => (
          <FileRow key={f.name} file={f} />
        ))}
      </ul>

      {/* Summary banner + close */}
      {session.done && (
        <div className="px-4 py-3 bg-green-50 border-t border-green-100 flex items-center justify-between">
          <span className="text-sm text-green-700">
            {session.processed > 0 && `${session.processed} ready`}
            {session.skipped > 0 && ` · ${session.skipped} skipped`}
            {session.failed > 0 && ` · ${session.failed} failed`}
          </span>
          <button
            onClick={onClose}
            className="text-xs text-green-600 hover:text-green-800 font-medium"
          >
            Close
          </button>
        </div>
      )}
    </div>
  );
}

// ── UploadDropzone ──────────────────────────────────────────────────────────

export default function UploadDropzone() {
  const [files, setFiles] = useState<File[]>([]);
  const [tags, setTags] = useState<string[]>([]);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const { start, isStreaming } = useUploadStream();
  const { uploadProgress, uploadSession, setUploadSession } = useFileStore();

  const handleDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const dropped = Array.from(e.dataTransfer.files);
    setFiles((prev) => [...prev, ...dropped]);
  };

  const handleSubmit = async () => {
    if (files.length === 0) return;
    const filesToUpload = files;
    const tagsStr = tags.join(",") || undefined;
    setFiles([]);
    setTags([]);
    await start(filesToUpload, tagsStr);
  };

  const handleClose = () => {
    setUploadSession(null);
  };

  return (
    <div className="space-y-3">
      {/* Progress panel — shown while streaming or after done */}
      {uploadSession && (
        <UploadProgressPanel session={uploadSession} onClose={handleClose} />
      )}

      {/* Dropzone — always visible unless actively streaming */}
      {!isStreaming && (
        <div className="rounded-lg border bg-white p-4 space-y-3">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            onClick={() => inputRef.current?.click()}
            className={`flex cursor-pointer flex-col items-center justify-center rounded-lg
              border-2 border-dashed px-4 py-8 transition-colors
              ${dragging ? "border-blue-400 bg-blue-50" : "border-gray-300 hover:border-gray-400"}`}
          >
            <svg className="h-8 w-8 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
            </svg>
            <p className="mt-2 text-sm text-gray-600">
              Drop files here or <span className="font-medium text-blue-600">browse</span>
            </p>
            <input
              ref={inputRef}
              type="file"
              multiple
              className="hidden"
              onChange={(e) => {
                const selected = Array.from(e.target.files ?? []);
                setFiles((prev) => [...prev, ...selected]);
                e.target.value = "";
              }}
            />
          </div>

          {files.length > 0 && (
            <div className="space-y-2">
              <div className="text-sm text-gray-600">
                {files.length} file{files.length > 1 ? "s" : ""} selected
              </div>
              <ul className="max-h-32 overflow-y-auto space-y-1 text-sm text-gray-700">
                {files.map((f, i) => (
                  <li key={`${f.name}-${i}`} className="flex items-center justify-between">
                    <span className="truncate">{f.name}</span>
                    <button
                      onClick={() => setFiles((prev) => prev.filter((_, j) => j !== i))}
                      className="ml-2 text-gray-400 hover:text-red-500"
                    >
                      <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                      </svg>
                    </button>
                  </li>
                ))}
              </ul>

              <TagEditor tags={tags} onChange={setTags} />

              <div className="flex items-center gap-2">
                <Button onClick={handleSubmit}>Upload</Button>
                {uploadProgress === "error" && (
                  <span className="text-sm text-red-600">Upload failed</span>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Inline spinner while streaming (before first session event) */}
      {isStreaming && !uploadSession && (
        <div className="rounded-lg border bg-white p-4 flex items-center gap-2 text-sm text-gray-600">
          <Spinner className="h-4 w-4 text-blue-500" />
          Starting upload…
        </div>
      )}
    </div>
  );
}
