import { useState, useRef, type DragEvent } from "react";
import Button from "@/components/ui/Button";
import TagEditor from "./TagEditor";
import { Spinner } from "@/components/ui/Badge";
import { useUploadDocuments } from "@/hooks/useDocuments";
import { useFileStore } from "@/stores/fileStore";

export default function UploadDropzone() {
  const [files, setFiles] = useState<File[]>([]);
  const [tags, setTags] = useState<string[]>([]);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const upload = useUploadDocuments();
  const { uploadProgress, setUploadProgress } = useFileStore();

  const handleDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const dropped = Array.from(e.dataTransfer.files);
    setFiles((prev) => [...prev, ...dropped]);
  };

  const handleSubmit = async () => {
    if (files.length === 0) return;
    setUploadProgress("uploading");
    try {
      await upload.mutateAsync({ files, tags: tags.join(",") || undefined });
      setFiles([]);
      setTags([]);
      setUploadProgress("done");
      setTimeout(() => setUploadProgress("idle"), 2000);
    } catch {
      setUploadProgress("error");
    }
  };

  return (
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
            <Button
              onClick={handleSubmit}
              disabled={uploadProgress === "uploading"}
            >
              {uploadProgress === "uploading" ? (
                <span className="flex items-center gap-2">
                  <Spinner className="h-4 w-4" /> Uploading...
                </span>
              ) : (
                "Upload"
              )}
            </Button>
            {uploadProgress === "done" && (
              <span className="text-sm text-green-600">Upload complete</span>
            )}
            {uploadProgress === "error" && (
              <span className="text-sm text-red-600">Upload failed</span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
