import { useState, useCallback, useEffect } from "react";
import { useSearchDocuments, useUploadJobPoller, useAllTags } from "@/hooks/useDocuments";
import { useFileStore } from "@/stores/fileStore";
import type { SearchParams } from "@/types/api";
import { apiFetch } from "@/api/client";
import SearchBar from "./SearchBar";
import FilterBar from "./FilterBar";
import FileTable from "./FileTable";
import UploadDropzone from "./UploadDropzone";
import BulkActions from "./BulkActions";
import ReprocessPanel from "./ReprocessPanel";
import InsightsCard from "./InsightsCard";

export default function FilesPage() {
  const [showUpload, setShowUpload] = useState(false);
  const [showInsights, setShowInsights] = useState(false);
  const [insights, setInsights] = useState<Record<string, unknown> | null>(null);
  const devMode = useFileStore((s) => s.devMode);
  const toggleDevMode = useFileStore((s) => s.toggleDevMode);

  // Poll for background upload jobs (catches uploads started before navigating away)
  useUploadJobPoller();

  useEffect(() => {
    if (showInsights && !insights) {
      apiFetch<Record<string, unknown>>("/documents/insights")
        .then(setInsights)
        .catch(() => {});
    }
  }, [showInsights, insights]);
  const [params, setParams] = useState<SearchParams>({
    q: "",
    tags: "",
    file_type: "",
    status: "",
    sort_by: "upload_timestamp",
    sort_order: "desc",
    page: 1,
    page_size: 20,
  });

  const { data, isLoading } = useSearchDocuments(params);
  const { data: availableTags = [] } = useAllTags();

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

      {/* Insights toggle */}
      <button
        onClick={() => setShowInsights((v) => !v)}
        className="inline-flex items-center gap-1.5 text-sm text-gray-600 hover:text-blue-600 transition-colors"
      >
        <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
            d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
        </svg>
        {showInsights ? "Hide Insights" : "Show Insights"}
      </button>

      {showInsights && <InsightsCard insights={insights} />}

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
          tag={params.tags ?? ""}
          availableTags={availableTags}
          onFileTypeChange={(v) => setParam("file_type", v)}
          onStatusChange={(v) => setParam("status", v)}
          onSortByChange={(v) => setParam("sort_by", v)}
          onTagChange={(v) => setParam("tags", v)}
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
