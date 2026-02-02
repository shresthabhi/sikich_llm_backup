import { useState, useEffect } from "react";
import Modal from "@/components/ui/Modal";
import Dropdown from "@/components/ui/Dropdown";
import Input from "@/components/ui/Input";
import Button from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Badge";
import { useTemplates } from "@/hooks/useTemplates";
import { generateDocument } from "@/api/documents";
import type { TemplateInfo } from "@/types/api";

interface GenerateFormProps {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export default function GenerateForm({ open, onClose, onSuccess }: GenerateFormProps) {
  const { data: templatesData, isLoading: loadingTemplates } = useTemplates();
  const templates = templatesData?.templates ?? [];

  const [selectedId, setSelectedId] = useState("");
  const [variables, setVariables] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const selected: TemplateInfo | undefined = templates.find(
    (t) => t.template_id === selectedId,
  );

  useEffect(() => {
    if (!selected) {
      setVariables({});
      return;
    }
    const init: Record<string, string> = {};
    for (const v of selected.variables) {
      init[v.name] = v.default ?? "";
    }
    setVariables(init);
  }, [selected]);

  const handleSubmit = async () => {
    if (!selectedId) return;
    setSubmitting(true);
    setError("");
    try {
      await generateDocument({
        template_id: selectedId,
        variables,
        output_format: "docx",
      });
      onSuccess();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title="Generate Document">
      <div className="space-y-4">
        {loadingTemplates ? (
          <div className="flex justify-center py-4">
            <Spinner />
          </div>
        ) : templates.length === 0 ? (
          <p className="text-sm text-gray-500">No templates available.</p>
        ) : (
          <>
            <Dropdown
              label="Template"
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              options={[
                { value: "", label: "Select a template..." },
                ...templates.map((t) => ({
                  value: t.template_id,
                  label: t.name,
                })),
              ]}
            />

            {selected?.description && (
              <p className="text-xs text-gray-500">{selected.description}</p>
            )}

            {selected?.variables.map((v) => (
              <Input
                key={v.name}
                label={v.label}
                value={variables[v.name] ?? ""}
                onChange={(e) =>
                  setVariables((prev) => ({
                    ...prev,
                    [v.name]: e.target.value,
                  }))
                }
                required={v.required}
                placeholder={v.default ?? ""}
              />
            ))}
          </>
        )}

        {error && <p className="text-sm text-red-600">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            onClick={handleSubmit}
            disabled={!selectedId || submitting}
          >
            {submitting ? (
              <span className="flex items-center gap-2">
                <Spinner className="h-4 w-4" /> Generating...
              </span>
            ) : (
              "Generate"
            )}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
