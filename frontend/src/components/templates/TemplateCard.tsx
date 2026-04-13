import Button from "@/components/ui/Button";
import type { TemplateListItem } from "@/types/api";

interface Props {
  template: TemplateListItem;
  onGenerate: (id: string) => void;
  onDelete: (id: string) => void;
}

export default function TemplateCard({ template, onGenerate, onDelete }: Props) {
  const uploaded = template.upload_timestamp
    ? new Date(template.upload_timestamp).toLocaleDateString()
    : "";

  return (
    <div className="flex flex-col justify-between rounded-xl border bg-white p-5 shadow-sm transition-shadow hover:shadow-md">
      <div>
        <div className="mb-1 flex items-center gap-2">
          <h3 className="text-sm font-semibold text-gray-900 truncate">
            {template.name}
          </h3>
          <span className="shrink-0 rounded-full bg-blue-50 px-2 py-0.5 text-xs font-medium text-blue-700">
            v{template.version}
          </span>
        </div>

        {template.description && (
          <p className="mb-3 text-xs text-gray-500 line-clamp-2">
            {template.description}
          </p>
        )}

        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-400">
          <span>{template.variable_count} variable{template.variable_count !== 1 ? "s" : ""}</span>
          {uploaded && <span>Uploaded {uploaded}</span>}
          {template.original_filename && (
            <span className="truncate max-w-[180px]" title={template.original_filename}>
              {template.original_filename}
            </span>
          )}
        </div>
      </div>

      <div className="mt-4 flex gap-2">
        <Button size="sm" onClick={() => onGenerate(template.template_id)}>
          Generate Document
        </Button>
        <Button
          size="sm"
          variant="danger"
          onClick={() => onDelete(template.template_id)}
        >
          Delete
        </Button>
      </div>
    </div>
  );
}
