import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Badge";
import { useToast } from "@/components/ui/Toast";
import TemplateCard from "./TemplateCard";
import TemplateUploadModal from "./TemplateUploadModal";
import { listTemplates, deleteTemplate } from "@/api/templates";

export default function TemplatesPage() {
  const navigate = useNavigate();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [uploadOpen, setUploadOpen] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["templates"],
    queryFn: listTemplates,
    staleTime: 30_000,
  });

  const templates = data?.templates ?? [];

  const handleDelete = async (id: string) => {
    if (!window.confirm("Delete this template? This cannot be undone.")) return;
    try {
      await deleteTemplate(id);
      toast("success","Template deleted");
      queryClient.invalidateQueries({ queryKey: ["templates"] });
    } catch (err) {
      toast("error",err instanceof Error ? err.message : "Delete failed");
    }
  };

  const handleGenerate = (id: string) => {
    navigate(`/templates/${id}/generate`);
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      {/* Header */}
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-gray-900">Templates</h1>
          <p className="mt-1 text-sm text-gray-500">
            Upload DOCX templates and generate documents from them
          </p>
        </div>
        <Button onClick={() => setUploadOpen(true)}>Upload Template</Button>
      </div>

      {/* Content */}
      {isLoading ? (
        <div className="flex justify-center py-16">
          <Spinner />
        </div>
      ) : templates.length === 0 ? (
        <div className="rounded-xl border-2 border-dashed border-gray-300 py-16 text-center">
          <svg className="mx-auto h-12 w-12 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
          </svg>
          <h3 className="mt-4 text-sm font-semibold text-gray-900">No templates yet</h3>
          <p className="mt-1 text-sm text-gray-500">
            Upload a .docx file with {"{{placeholder}}"} markers to get started.
          </p>
          <div className="mt-4">
            <Button onClick={() => setUploadOpen(true)}>Upload Template</Button>
          </div>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {templates.map((t) => (
            <TemplateCard
              key={t.template_id}
              template={t}
              onGenerate={handleGenerate}
              onDelete={handleDelete}
            />
          ))}
        </div>
      )}

      {/* Upload modal */}
      <TemplateUploadModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onSuccess={() =>
          queryClient.invalidateQueries({ queryKey: ["templates"] })
        }
      />
    </div>
  );
}
