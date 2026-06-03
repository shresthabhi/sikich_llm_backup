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

function formatUploadDate(iso?: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function formatFileSize(bytes?: number | null): string | null {
  if (bytes === null || bytes === undefined) return null;
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// Conflict resolution UI: lists each existing doc that shares this filename and
// lets the user pick which one to replace (with a confirm step, since replace
// deletes the old version). Single candidate → one row; 2+ → a picker.
function ConflictPanel({
  file,
  onReplace,
}: {
  file: UploadFileState;
  onReplace: (name: string, oldHash: string) => void;
}) {
  const [confirmingHash, setConfirmingHash] = useState<string | null>(null);
  const candidates = file.candidates ?? [];
  const multiple = candidates.length > 1;

  return (
    <div className="mt-1 ml-6 space-y-1.5">
      <p className="text-xs text-amber-700">
        {multiple
          ? `${candidates.length} existing documents share this name — choose which to replace:`
          : "A different version already exists. Replace it?"}
      </p>
      <ul className="space-y-1">
        {candidates.map((c) => {
          const date = formatUploadDate(c.upload_timestamp);
          const size = formatFileSize(c.file_size);
          const meta = [date, size].filter(Boolean).join(" · ");
          const isConfirming = confirmingHash === c.file_hash;
          return (
            <li
              key={c.file_hash}
              className="flex items-center justify-between gap-2 rounded border border-amber-200 bg-amber-50 px-2 py-1 text-xs"
            >
              <span className="min-w-0 flex-1 truncate text-gray-600">
                {c.original_filename}
                {meta && <span className="text-gray-400"> · {meta}</span>}
              </span>
              {isConfirming ? (
                <span className="flex flex-shrink-0 items-center gap-1.5">
                  <span className="text-amber-700">Delete old &amp; replace?</span>
                  <button
                    onClick={() => onReplace(file.name, c.file_hash)}
                    className="rounded bg-amber-600 px-2 py-0.5 font-medium text-white hover:bg-amber-700"
                  >
                    Confirm
                  </button>
                  <button
                    onClick={() => setConfirmingHash(null)}
                    className="text-gray-500 hover:text-gray-700"
                  >
                    Cancel
                  </button>
                </span>
              ) : (
                <button
                  onClick={() => setConfirmingHash(c.file_hash)}
                  className="flex-shrink-0 rounded border border-amber-400 px-2 py-0.5 font-medium text-amber-700 hover:bg-amber-100"
                >
                  Replace
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

// Inline confirm UI for the rename action. Two clicks: [Rename] → [Confirm] /
// [Cancel]. Confirm hits the API. The stored name and the incoming name are
// shown side by side so the user knows exactly what changes.
function RenameAction({
  storedName,
  newName,
  onConfirm,
}: {
  storedName: string;
  storedHash: string;
  newName: string;
  onConfirm: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  if (!confirming) {
    return (
      <div className="mt-1 flex items-center gap-2">
        <button
          onClick={() => setConfirming(true)}
          className="rounded border border-amber-400 px-2 py-0.5 text-xs font-medium text-amber-700 hover:bg-amber-100"
        >
          Rename to “{newName}”
        </button>
        <span className="text-xs text-gray-500">
          Same content — no re-upload needed.
        </span>
      </div>
    );
  }
  return (
    <div className="mt-1 flex items-center gap-1.5 text-xs">
      <span className="text-amber-700">
        Rename “{storedName}” → “{newName}”?
      </span>
      <button
        onClick={() => {
          setConfirming(false);
          onConfirm();
        }}
        className="rounded bg-amber-600 px-2 py-0.5 font-medium text-white hover:bg-amber-700"
      >
        Confirm
      </button>
      <button
        onClick={() => setConfirming(false)}
        className="text-gray-500 hover:text-gray-700"
      >
        Cancel
      </button>
    </div>
  );
}

function FileRow({
  file,
  onReplace,
  onRename,
}: {
  file: UploadFileState;
  onReplace: (name: string, oldHash: string) => void;
  onRename: (rowName: string, storedHash: string, newFilename: string) => void;
}) {
  const isActive = file.stage === "active";
  const isDone = file.stage === "done";
  const isSkipped = file.stage === "skipped";
  const isFailed = file.stage === "failed";
  const isQueued = file.stage === "queued";
  const isConflict = file.stage === "name_conflict";
  const isRenamed = file.stage === "renamed";

  // "Same content, different filename" — duplicate skip carries the stored
  // doc's hash + original name in `existing`. When the stored name differs
  // from what the user just uploaded, we can offer a Rename instead of
  // forcing the user to live with the old label.
  const storedName = file.existing?.original_filename ?? null;
  const storedHash = (file.existing as { file_hash?: string } | undefined)?.file_hash ?? null;
  const canRename =
    isSkipped &&
    !!storedName &&
    !!storedHash &&
    storedName !== file.name &&
    file.reason === "duplicate";

  return (
    <li className="py-1.5 border-b border-gray-100 last:border-0">
      <div className="flex items-center gap-2 text-sm">
        {/* Status icon */}
        <span className="w-4 flex-shrink-0 text-center">
          {isDone && <span className="text-green-500">✓</span>}
          {isActive && <Spinner className="h-3.5 w-3.5 text-blue-500" />}
          {isQueued && <span className="text-gray-300">○</span>}
          {isSkipped && <span className="text-amber-500">–</span>}
          {isFailed && <span className="text-red-500">✗</span>}
          {isConflict && <span className="text-amber-500">!</span>}
          {isRenamed && <span className="text-green-500">✓</span>}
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
                    : isConflict
                      ? "text-amber-700 font-medium"
                      : "text-gray-400"
          }`}
        >
          {file.name}
        </span>

        {/* Right-side label — short status hint only; full message renders below */}
        <span className="flex-shrink-0 text-xs text-right">
          {isDone && file.chunks !== undefined && (
            <span className="text-green-600">Indexed · {file.chunks} chunks</span>
          )}
          {isQueued && <span className="text-gray-400">Queued</span>}
          {isSkipped && <span className="text-amber-600">Skipped</span>}
          {isFailed && <span className="text-red-500">Failed</span>}
          {isConflict && <span className="text-amber-600">Action needed</span>}
          {isRenamed && <span className="text-green-600">Renamed</span>}
        </span>
      </div>

      {/* Outcome message — full width, wraps freely so nothing gets clipped. */}
      {isSkipped && (
        <div className="mt-1 ml-6 text-xs text-amber-700 break-words">
          {file.reasonMessage ?? "Already uploaded."}
          {(() => {
            const date = formatUploadDate(file.existing?.upload_timestamp);
            return date ? <span className="text-gray-500"> · {date}</span> : null;
          })()}
          {canRename && (
            <RenameAction
              storedName={storedName!}
              storedHash={storedHash!}
              newName={file.name}
              onConfirm={() => onRename(file.name, storedHash!, file.name)}
            />
          )}
        </div>
      )}
      {isRenamed && (
        <div className="mt-1 ml-6 text-xs text-green-700 break-words">
          {file.reasonMessage ?? "Renamed."}
        </div>
      )}
      {isFailed && (
        <div className="mt-1 ml-6 text-xs text-red-600 break-words">
          {file.reasonMessage ?? file.error ?? "Upload failed."}
        </div>
      )}

      {/* Conflict resolution: replace an existing version */}
      {isConflict && <ConflictPanel file={file} onReplace={onReplace} />}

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
  onReplace,
  onRename,
}: {
  session: UploadSessionState;
  onClose: () => void;
  onReplace: (name: string, oldHash: string) => void;
  onRename: (rowName: string, storedHash: string, newFilename: string) => void;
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
          <FileRow key={f.name} file={f} onReplace={onReplace} onRename={onRename} />
        ))}
      </ul>

      {/* Summary banner + close */}
      {session.done && (() => {
        const conflictFiles = session.files.filter((f) => f.stage === "name_conflict");
        const duplicateFiles = session.files.filter((f) => f.stage === "skipped" && f.reason === "duplicate");
        const failedFiles = session.files.filter((f) => f.stage === "failed");
        const n = session.processed;

        const lines: { text: string; sub?: string; color: string }[] = [];

        if (n > 0) {
          lines.push({
            text: n === 1
              ? `"${session.files.find((f) => f.stage === "done" || f.stage === "renamed")?.name ?? "File"}" indexed and ready`
              : `${n} files indexed and ready`,
            color: "text-green-700",
          });
        }

        for (const f of duplicateFiles) {
          lines.push({ text: `"${f.name}" already in your library`, color: "text-amber-700" });
        }

        for (const f of conflictFiles) {
          lines.push({ text: `"${f.name}" has a naming conflict`, color: "text-amber-700" });
        }

        for (const f of failedFiles) {
          lines.push({ text: `"${f.name}" couldn't be processed`, color: "text-red-600" });
        }

        if (lines.length === 0) lines.push({ text: "Done", color: "text-gray-600" });

        const bannerBg = failedFiles.length > 0
          ? "bg-red-50 border-t border-red-100"
          : conflictFiles.length > 0 || duplicateFiles.length > 0
            ? "bg-amber-50 border-t border-amber-100"
            : "bg-green-50 border-t border-green-100";

        return (
          <div className={`px-4 py-3 ${bannerBg} flex items-start justify-between gap-3`}>
            <div className="flex flex-col gap-0.5">
              {lines.map((l, i) => (
                <span key={i} className={`text-sm ${l.color}`}>{l.text}</span>
              ))}
            </div>
            <button
              onClick={onClose}
              className="flex-shrink-0 text-xs text-gray-500 hover:text-gray-700 font-medium mt-0.5"
            >
              Close
            </button>
          </div>
        );
      })()}
    </div>
  );
}

// ── UploadDropzone ──────────────────────────────────────────────────────────

export default function UploadDropzone() {
  const [files, setFiles] = useState<File[]>([]);
  const [tags, setTags] = useState<string[]>([]);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  // Retain the actual File objects by name so a Replace action can re-send the
  // bytes — the upload session only tracks names, not the File payloads.
  const filesByName = useRef<Map<string, File>>(new Map());
  const { start, replace, rename, isStreaming } = useUploadStream();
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
    filesByName.current = new Map(filesToUpload.map((f) => [f.name, f]));
    setFiles([]);
    setTags([]);
    await start(filesToUpload, tagsStr);
  };

  const handleReplace = (name: string, oldHash: string) => {
    const file = filesByName.current.get(name);
    if (!file) return;
    void replace(oldHash, file);
  };

  const handleRename = (rowName: string, storedHash: string, newFilename: string) => {
    void rename(storedHash, newFilename, rowName);
  };

  const handleClose = () => {
    setUploadSession(null);
  };

  return (
    <div className="space-y-3">
      {/* Progress panel — shown while streaming or after done */}
      {uploadSession && (
        <UploadProgressPanel
          session={uploadSession}
          onClose={handleClose}
          onReplace={handleReplace}
          onRename={handleRename}
        />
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
