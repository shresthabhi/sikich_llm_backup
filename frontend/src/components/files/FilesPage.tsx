import { useState, useCallback } from "react";
import { useSearchDocuments } from "@/hooks/useDocuments";
import { useFileStore } from "@/stores/fileStore";
import type { SearchParams } from "@/types/api";
import SearchBar from "./SearchBar";
import FilterBar from "./FilterBar";
import FileTable from "./FileTable";
import UploadDropzone from "./UploadDropzone";
import BulkActions from "./BulkActions";
import ReprocessPanel from "./ReprocessPanel";

export default function FilesPage() {
  const [showUpload, setShowUpload] = useState(false);
  const devMode = useFileStore((s) => s.devMode);
  const toggleDevMode = useFileStore((s) => s.toggleDevMode);
  const [params, setParams] = useState<SearchParams>({
    q: "",
    file_type: "",
    status: "",
    sort_by: "upload_timestamp",
    sort_order: "desc",
    page: 1,
    page_size: 20,
  });

  const { data, isLoading } = useSearchDocuments(params);

  const setParam = useCallback(
    <K extends keyof SearchParams>(key: K, value: SearchParams[K]) => {
      setParams((p) => {
        // Skip no-op updates — avoids resetting page when value didn't change
        if (p[key] === value) return p;
        return {
          ...p,
          [key]: value,
          page: key === "page" ? (value as number) : 1,
        };
      });
    },
    [],
  );

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-gray-900">Files</h1>
        <div className="flex items-center gap-3">
          {/* Developer mode toggle */}
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <span className="text-xs text-gray-500">Dev</span>
            <button
              role="switch"
              aria-checked={devMode}
              onClick={toggleDevMode}
              className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors
                ${devMode ? "bg-blue-600" : "bg-gray-300"}`}
            >
              <span
                className={`inline-block h-3.5 w-3.5 rounded-full bg-white transition-transform
                  ${devMode ? "translate-x-4" : "translate-x-0.5"}`}
              />
            </button>
          </label>

          <button
            onClick={() => setShowUpload((v) => !v)}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2
              text-sm font-medium text-white hover:bg-blue-700"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            Upload
          </button>
        </div>
      </div>

      {showUpload && <UploadDropzone />}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="w-full sm:max-w-xs">
          <SearchBar
            value={params.q ?? ""}
            onChange={(v) => setParam("q", v)}
          />
        </div>
        <FilterBar
          fileType={params.file_type ?? ""}
          status={params.status ?? ""}
          sortBy={params.sort_by ?? "upload_timestamp"}
          onFileTypeChange={(v) => setParam("file_type", v)}
          onStatusChange={(v) => setParam("status", v)}
          onSortByChange={(v) => setParam("sort_by", v)}
        />
      </div>

      <BulkActions />

      {devMode && <ReprocessPanel />}

      <FileTable
        items={data?.items ?? []}
        total={data?.total ?? 0}
        page={params.page ?? 1}
        totalPages={data?.total_pages ?? 1}
        onPageChange={(p) => setParam("page", p)}
        isLoading={isLoading}
        devMode={devMode}
      />
    </div>
  );
}
