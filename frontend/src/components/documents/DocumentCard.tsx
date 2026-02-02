import Button from "@/components/ui/Button";

interface DocumentCardProps {
  filename: string;
  clientName?: string;
  generationDate?: string;
  templateId?: string;
  onDownload?: () => void;
  onDelete?: () => void;
}

export default function DocumentCard({
  filename,
  clientName,
  generationDate,
  templateId,
  onDownload,
  onDelete,
}: DocumentCardProps) {
  return (
    <div className="rounded-lg border bg-white p-4 shadow-sm hover:shadow-md transition-shadow">
      <div className="flex items-start justify-between">
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-sm font-semibold text-gray-900">
            {filename}
          </h3>
          <div className="mt-1 space-y-0.5 text-xs text-gray-500">
            {clientName && <p>Client: {clientName}</p>}
            {templateId && <p>Template: {templateId}</p>}
            {generationDate && (
              <p>
                Generated:{" "}
                {new Date(generationDate).toLocaleDateString("en-US", {
                  month: "short",
                  day: "numeric",
                  year: "numeric",
                })}
              </p>
            )}
          </div>
        </div>

        <div className="flex shrink-0 gap-1 ml-3">
          {onDownload && (
            <Button variant="ghost" size="sm" onClick={onDownload}>
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
              </svg>
            </Button>
          )}
          {onDelete && (
            <Button variant="ghost" size="sm" onClick={onDelete}>
              <svg className="h-4 w-4 text-red-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
              </svg>
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
