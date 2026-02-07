import Dropdown from "@/components/ui/Dropdown";

interface FilterBarProps {
  fileType: string;
  status: string;
  sortBy: string;
  onFileTypeChange: (v: string) => void;
  onStatusChange: (v: string) => void;
  onSortByChange: (v: string) => void;
}

const fileTypeOptions = [
  { value: "", label: "All types" },
  { value: "pdf", label: "PDF" },
  { value: "docx", label: "DOCX" },
  { value: "xlsx", label: "XLSX" },
  { value: "pptx", label: "PPTX" },
  { value: "txt", label: "TXT" },
  { value: "csv", label: "CSV" },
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
  onFileTypeChange,
  onStatusChange,
  onSortByChange,
}: FilterBarProps) {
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
