import type { TemplateMeta } from "@/types/presentations";
import { slideThumbnailUrl } from "@/api/presentations";

interface TemplatePickerProps {
  templates: TemplateMeta[];
  onSelect: (templateId: string) => void;
  selectedId?: string | null;
}

export default function TemplatePicker({
  templates,
  onSelect,
  selectedId,
}: TemplatePickerProps) {
  if (templates.length === 0) {
    return (
      <div className="py-3 text-sm text-gray-500">
        No templates available. Upload a PPTX template to get started.
      </div>
    );
  }

  return (
    <div className="flex gap-3 overflow-x-auto pb-2 pt-1 scrollbar-thin">
      {templates.map((t) => {
        const isSelected = selectedId === t.template_id;
        return (
          <button
            key={t.template_id}
            onClick={() => onSelect(t.template_id)}
            className={`group flex-shrink-0 rounded-lg border-2 bg-white p-2 text-left transition-all hover:shadow-md ${
              isSelected
                ? "border-blue-500 ring-2 ring-blue-200"
                : "border-gray-200 hover:border-blue-300"
            }`}
            style={{ width: 180 }}
          >
            <div className="relative mb-2 aspect-[16/9] w-full overflow-hidden rounded bg-gray-100">
              <img
                src={slideThumbnailUrl(t.template_id, 0)}
                alt={t.name}
                className="h-full w-full object-cover"
                loading="lazy"
                onError={(e) => {
                  (e.target as HTMLImageElement).style.display = "none";
                }}
              />
              {isSelected && (
                <div className="absolute inset-0 flex items-center justify-center bg-blue-600/20">
                  <svg
                    className="h-6 w-6 text-blue-600"
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={2.5}
                      d="M5 13l4 4L19 7"
                    />
                  </svg>
                </div>
              )}
            </div>
            <p className="truncate text-xs font-medium text-gray-800">
              {t.name}
            </p>
            <p className="text-[10px] text-gray-500">
              {t.slides} slide{t.slides !== 1 ? "s" : ""}
            </p>
          </button>
        );
      })}
    </div>
  );
}
