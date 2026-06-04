import { useId } from "react";
import Dropdown from "@/components/ui/Dropdown";

interface FilterBarProps {
  fileType: string;
  status: string;
  sortBy: string;
  tag: string;
  availableTags: string[];
  onFileTypeChange: (v: string) => void;
  onStatusChange: (v: string) => void;
  onSortByChange: (v: string) => void;
  onTagChange: (v: string) => void;
}

const fileTypeOptions = [
  { value: "", label: "All types" },
  { value: "pdf", label: "PDF" },
  { value: "word", label: "Word (DOCX/DOC)" },
  { value: "excel", label: "Excel (XLSX/XLS)" },
  { value: "powerpoint", label: "PowerPoint (PPTX/PPT)" },
  { value: "text", label: "Text (TXT/MD/CSV)" },
  { value: "image", label: "Image" },
];

const statusOptions = [
  { value: "", label: "All statuses" },
  { value: "indexed", label: "Indexed" },
  { value: "pending", label: "Pending" },
  { value: "failed", label: "Failed" },
];

const sortOptions = [
  { value: "upload_timestamp", label: "Date uploaded" },
  { value: "original_filename", label: "Filename" },
  { value: "file_size", label: "File size" },
];

export default function FilterBar({
  fileType,
  status,
  sortBy,
  tag,
  availableTags,
  onFileTypeChange,
  onStatusChange,
  onSortByChange,
  onTagChange,
}: FilterBarProps) {
  const datalistId = useId();

  return (
    <div className="flex flex-wrap gap-3">
      <div className="w-36">
        <Dropdown
          options={fileTypeOptions}
          value={fileType}
          onChange={(e) => onFileTypeChange(e.target.value)}
        />
      </div>
      <div className="w-36">
        <Dropdown
          options={statusOptions}
          value={status}
          onChange={(e) => onStatusChange(e.target.value)}
        />
      </div>
      <div className="w-44 relative">
        <input
          type="text"
          list={datalistId}
          value={tag}
          onChange={(e) => onTagChange(e.target.value)}
          placeholder="Filter by tag…"
          className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 pr-7 text-sm
            text-gray-900 placeholder-gray-400 focus:border-blue-500 focus:outline-none
            focus:ring-1 focus:ring-blue-500"
        />
        {tag && (
          <button
            type="button"
            onClick={() => onTagChange("")}
            aria-label="Clear tag filter"
            className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        )}
        <datalist id={datalistId}>
          {availableTags.map((t) => (
            <option key={t} value={t} />
          ))}
        </datalist>
      </div>
      <div className="w-40">
        <Dropdown
          options={sortOptions}
          value={sortBy}
          onChange={(e) => onSortByChange(e.target.value)}
        />
      </div>
    </div>
  );
}
