import { useState, useRef, useEffect } from "react";
import { usePresentationStore } from "@/stores/presentationStore";
import {
  listTemplates,
  getTemplate,
  deleteTemplate,
  slideThumbnailUrl,
} from "@/api/presentations";
import type { TemplateDetail, SlideTypeInfo } from "@/types/presentations";

interface Props {
  open: boolean;
  onClose: () => void;
}

export default function TemplateManager({ open, onClose }: Props) {
  const { templates, setTemplates, setSelectedTemplate, setTemplateDetail } =
    usePresentationStore();

  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [expandedDetail, setExpandedDetail] = useState<TemplateDetail | null>(
    null,
  );
  const [uploading, setUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Refresh templates when panel opens
  useEffect(() => {
    if (open) {
      listTemplates()
        .then(setTemplates)
        .catch(() => {});
    }
  }, [open, setTemplates]);

  const handleExpand = async (templateId: string) => {
    if (expandedId === templateId) {
      setExpandedId(null);
      setExpandedDetail(null);
      return;
    }
    setExpandedId(templateId);
    try {
      const detail = await getTemplate(templateId);
      setExpandedDetail(detail);
    } catch {
      setExpandedDetail(null);
    }
  };

  const handleSelect = async (templateId: string) => {
    setSelectedTemplate(templateId);
    try {
      const detail = await getTemplate(templateId);
      setTemplateDetail(detail);
    } catch {}
    onClose();
  };

  const handleDelete = async (templateId: string) => {
    setDeletingId(templateId);
    try {
      await deleteTemplate(templateId);
      const updated = await listTemplates();
      setTemplates(updated);
      if (expandedId === templateId) {
        setExpandedId(null);
        setExpandedDetail(null);
      }
    } catch {} finally {
      setDeletingId(null);
    }
  };

  const handleUpload = async (file: File) => {
    if (!file.name.endsWith(".pptx")) {
      setUploadStatus("Please upload a .pptx file");
      return;
    }
    setUploading(true);
    setUploadStatus("Analyzing template...");

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("name", file.name.replace(".pptx", ""));

      const response = await fetch("/api/presentations/templates", {
        method: "POST",
        body: formData,
      });

      const reader = response.body?.getReader();
      const decoder = new TextDecoder();

      if (reader) {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          const text = decoder.decode(value, { stream: true });
          for (const line of text.split("\n")) {
            if (!line.startsWith("data: ")) continue;
            try {
              const event = JSON.parse(line.slice(6));
              if (event.type === "progress")
                setUploadStatus(event.message);
              if (event.type === "done")
                setUploadStatus("Template registered!");
              if (event.type === "error")
                setUploadStatus(`Error: ${event.message}`);
            } catch {}
          }
        }
      }

      const updated = await listTemplates();
      setTemplates(updated);
    } catch (err: any) {
      setUploadStatus(`Upload failed: ${err?.message ?? "Unknown error"}`);
    } finally {
      setUploading(false);
      setTimeout(() => setUploadStatus(""), 3000);
    }
  };

  return (
    <>
      {/* Backdrop */}
      {open && (
        <div
          className="fixed inset-0 z-40 bg-black/20 transition-opacity"
          onClick={onClose}
        />
      )}

      {/* Slide-over panel */}
      <div
        className={`fixed inset-y-0 left-0 z-50 w-96 max-w-[85vw] transform bg-white shadow-xl transition-transform duration-300 ease-in-out ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-full flex-col">
          {/* Header */}
          <div className="flex items-center justify-between border-b px-4 py-3">
            <h2 className="text-lg font-semibold text-gray-900">Templates</h2>
            <button
              onClick={onClose}
              className="rounded-md p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
            >
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

          {/* Template list */}
          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {templates.length === 0 && !uploading && (
              <div className="py-8 text-center text-sm text-gray-400">
                No templates yet. Upload a .pptx file to get started.
              </div>
            )}

            {templates.map((tmpl) => {
              const templateId = tmpl.template_id;
              const isExpanded = expandedId === templateId;

              return (
                <div
                  key={tmpl.template_id}
                  className="rounded-lg border border-gray-200 bg-white overflow-hidden"
                >
                  {/* Template card header */}
                  <div
                    className="flex items-center gap-3 p-3 cursor-pointer hover:bg-gray-50 transition-colors"
                    onClick={() => handleExpand(templateId)}
                  >
                    {/* Thumbnail */}
                    <div className="h-14 w-20 flex-shrink-0 overflow-hidden rounded border border-gray-100 bg-gray-50">
                      <img
                        src={slideThumbnailUrl(templateId, 0)}
                        alt={tmpl.name}
                        className="h-full w-full object-cover"
                        onError={(e) => {
                          (e.target as HTMLImageElement).style.display = "none";
                        }}
                      />
                    </div>

                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium text-gray-900 truncate">
                        {tmpl.name}
                      </p>
                      <p className="text-xs text-gray-500">
                        {tmpl.slides} slides
                      </p>
                    </div>

                    {/* Expand arrow */}
                    <svg
                      className={`h-4 w-4 text-gray-400 transition-transform ${isExpanded ? "rotate-180" : ""}`}
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                    >
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                    </svg>
                  </div>

                  {/* Expanded detail */}
                  {isExpanded && expandedDetail && (
                    <div className="border-t bg-gray-50 p-3">
                      {/* Slide thumbnails grid */}
                      <p className="mb-2 text-xs font-medium text-gray-600 uppercase tracking-wide">
                        Slide Types
                      </p>
                      <div className="grid grid-cols-3 gap-2 mb-3">
                        {expandedDetail.slide_types.map((st: SlideTypeInfo) => (
                          <div key={st.slide_id} className="text-center">
                            <div className="aspect-video overflow-hidden rounded border border-gray-200 bg-white mb-1">
                              <img
                                src={st.thumbnail_url}
                                alt={st.display_name}
                                className="h-full w-full object-cover"
                                onError={(e) => {
                                  (e.target as HTMLImageElement).style.display = "none";
                                }}
                              />
                            </div>
                            <p className="text-[10px] text-gray-600 leading-tight truncate">
                              {st.display_name}
                            </p>
                          </div>
                        ))}
                      </div>

                      {/* Action buttons */}
                      <div className="flex gap-2">
                        <button
                          onClick={() => handleSelect(templateId)}
                          className="flex-1 rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 transition-colors"
                        >
                          Use this template
                        </button>
                        <button
                          onClick={() => handleDelete(templateId)}
                          disabled={deletingId === templateId}
                          className="rounded-md border border-red-200 px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 transition-colors disabled:opacity-50"
                        >
                          {deletingId === templateId ? (
                            <span className="inline-flex items-center gap-1">
                              <span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-red-400 border-t-transparent" />
                              Deleting...
                            </span>
                          ) : "Delete"}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Upload area */}
          <div className="border-t p-4">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pptx"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) handleUpload(file);
                e.target.value = "";
              }}
            />

            {uploadStatus && (
              <div className="mb-2 rounded-md bg-blue-50 px-3 py-2 text-xs text-blue-700">
                {uploading && (
                  <span className="mr-2 inline-block h-3 w-3 animate-spin rounded-full border-2 border-blue-400 border-t-transparent" />
                )}
                {uploadStatus}
              </div>
            )}

            <button
              onClick={() => fileInputRef.current?.click()}
              disabled={uploading}
              className="w-full rounded-lg border-2 border-dashed border-gray-300 px-4 py-3 text-sm text-gray-500 hover:border-blue-400 hover:text-blue-600 hover:bg-blue-50 transition-colors disabled:opacity-50"
            >
              <svg className="mx-auto mb-1 h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
              </svg>
              Upload .pptx Template
            </button>
          </div>
        </div>
      </div>
    </>
  );
}
