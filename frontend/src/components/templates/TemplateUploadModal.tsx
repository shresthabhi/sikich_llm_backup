import { useState, useRef } from "react";
import Modal from "@/components/ui/Modal";
import Input from "@/components/ui/Input";
import { Textarea } from "@/components/ui/Input";
import Button from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Badge";
import { uploadTemplate } from "@/api/templates";
import type { TemplateVariable } from "@/types/api";

interface Props {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

type Step = "upload" | "review";

export default function TemplateUploadModal({ open, onClose, onSuccess }: Props) {
  const [step, setStep] = useState<Step>("upload");
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [variables, setVariables] = useState<TemplateVariable[]>([]);
  const fileRef = useRef<HTMLInputElement>(null);

  const reset = () => {
    setStep("upload");
    setFile(null);
    setName("");
    setDescription("");
    setLoading(false);
    setError("");
    setVariables([]);
  };

  const handleClose = () => {
    reset();
    onClose();
  };

  const handleAnalyze = async () => {
    if (!file || !name) return;
    setLoading(true);
    setError("");
    try {
      const result = await uploadTemplate(file, name, description);
      setVariables(result.variables);
      setStep("review");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setLoading(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const f = e.dataTransfer.files[0];
    if (f && f.name.endsWith(".docx")) {
      setFile(f);
      if (!name) setName(f.name.replace(/\.docx$/i, ""));
    }
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (f) {
      setFile(f);
      if (!name) setName(f.name.replace(/\.docx$/i, ""));
    }
  };

  return (
    <Modal open={open} onClose={handleClose} title={step === "upload" ? "Upload Template" : "Review Detected Variables"}>
      <div className="space-y-4">
        {step === "upload" && (
          <>
            {/* Drop zone */}
            <div
              className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 transition-colors cursor-pointer ${
                file ? "border-blue-400 bg-blue-50" : "border-gray-300 hover:border-gray-400"
              }`}
              onDragOver={(e) => e.preventDefault()}
              onDrop={handleDrop}
              onClick={() => fileRef.current?.click()}
            >
              <input
                ref={fileRef}
                type="file"
                accept=".docx"
                className="hidden"
                onChange={handleFileSelect}
              />
              {file ? (
                <div className="text-center">
                  <p className="text-sm font-medium text-blue-700">{file.name}</p>
                  <p className="text-xs text-gray-500 mt-1">
                    {(file.size / 1024).toFixed(1)} KB
                  </p>
                </div>
              ) : (
                <div className="text-center">
                  <svg className="mx-auto h-10 w-10 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
                  </svg>
                  <p className="mt-2 text-sm text-gray-600">
                    Drop a .docx template or click to browse
                  </p>
                </div>
              )}
            </div>

            <Input
              label="Template Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Managed Services SOW"
              required
            />

            <Textarea
              label="Description (optional)"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Brief description of this template..."
            />
          </>
        )}

        {step === "review" && (
          <div>
            <p className="mb-3 text-sm text-gray-600">
              Detected <strong>{variables.length}</strong> variable{variables.length !== 1 ? "s" : ""} in the template.
              Review below and save.
            </p>
            <div className="max-h-72 overflow-y-auto rounded-lg border">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-gray-50">
                  <tr className="text-left text-xs text-gray-500">
                    <th className="px-3 py-2">Variable</th>
                    <th className="px-3 py-2">Type</th>
                    <th className="px-3 py-2">Required</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {variables.map((v) => (
                    <tr key={v.variable_id} className="hover:bg-gray-50">
                      <td className="px-3 py-2">
                        <div className="font-medium text-gray-900">{v.display_name}</div>
                        <div className="text-xs text-gray-400">{v.description}</div>
                      </td>
                      <td className="px-3 py-2">
                        <span className="rounded bg-gray-100 px-1.5 py-0.5 text-xs font-medium text-gray-700">
                          {v.type}
                        </span>
                      </td>
                      <td className="px-3 py-2">
                        {v.required ? (
                          <span className="text-red-500 text-xs font-medium">Required</span>
                        ) : (
                          <span className="text-gray-400 text-xs">Optional</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {error && <p className="text-sm text-red-600">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={handleClose}>
            Cancel
          </Button>
          {step === "upload" && (
            <Button onClick={handleAnalyze} disabled={!file || !name || loading}>
              {loading ? (
                <span className="flex items-center gap-2">
                  <Spinner className="h-4 w-4" /> Analyzing...
                </span>
              ) : (
                "Upload & Analyze"
              )}
            </Button>
          )}
          {step === "review" && (
            <Button
              onClick={() => {
                handleClose();
                onSuccess();
              }}
            >
              Done
            </Button>
          )}
        </div>
      </div>
    </Modal>
  );
}
