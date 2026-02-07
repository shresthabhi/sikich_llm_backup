import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { listDocuments, deleteDocument } from "@/api/documents";
import type { DocumentMeta } from "@/types/api";
import Button from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Badge";
import EmptyState from "@/components/ui/EmptyState";
import DocumentCard from "./DocumentCard";
import GenerateForm from "./GenerateForm";

export default function DocumentsPage() {
  const [showGenerate, setShowGenerate] = useState(false);
  const qc = useQueryClient();

  const { data: docs, isLoading } = useQuery<DocumentMeta[]>({
    queryKey: ["generated-docs"],
    queryFn: () => listDocuments("generated"),
  });

  const handleDelete = async (hash: string) => {
    if (!confirm("Delete this generated document?")) return;
    await deleteDocument(hash);
    qc.invalidateQueries({ queryKey: ["generated-docs"] });
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-gray-900">
          Generated Documents
        </h1>
        <Button onClick={() => setShowGenerate(true)}>
          <span className="flex items-center gap-2">
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            Generate New
          </span>
        </Button>
      </div>

      {isLoading ? (
        <div className="flex justify-center py-12">
          <Spinner className="h-8 w-8" />
        </div>
      ) : !docs || docs.length === 0 ? (
        <EmptyState
          icon="document"
          title="No generated documents"
          description="Generate a document from a template to get started"
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {docs.map((d) => (
            <DocumentCard
              key={d.file_hash}
              filename={d.original_filename}
              clientName={d.custom_fields?.client_name as string | undefined}
              generationDate={d.upload_timestamp ?? undefined}
              templateId={d.custom_fields?.template_id as string | undefined}
              onDelete={() => handleDelete(d.file_hash)}
            />
          ))}
        </div>
      )}

      <GenerateForm
        open={showGenerate}
        onClose={() => setShowGenerate(false)}
        onSuccess={() =>
          qc.invalidateQueries({ queryKey: ["generated-docs"] })
        }
      />
    </div>
  );
}
