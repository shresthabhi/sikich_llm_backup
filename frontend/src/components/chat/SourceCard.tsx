import { useState, type ReactNode } from "react";
import type { SourceItem } from "@/types/api";
import { useChatStore } from "@/stores/chatStore";

function escapeRegex(str: string) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function highlightTerms(text: string, query?: string): ReactNode {
  if (!query) return text;
  const terms = query.split(/\s+/).filter((t) => t.length > 3);
  if (!terms.length) return text;

  const regex = new RegExp(`(${terms.map(escapeRegex).join("|")})`, "gi");
  const parts = text.split(regex);

  return parts.map((part, i) =>
    regex.test(part) ? (
      <mark key={i} className="bg-yellow-200 rounded px-0.5">
        {part}
      </mark>
    ) : (
      part
    ),
  );
}

export default function SourceCard({
  source,
  query,
}: {
  source: SourceItem;
  query?: string;
}) {
  const [expanded, setExpanded] = useState(false);
  const { anonymizedMode } = useChatStore();

  return (
    <div className="rounded-lg border bg-gray-50 text-sm">
      <button
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between px-3 py-2 text-left hover:bg-gray-100 rounded-t-lg transition-colors"
        title="Click to expand source details"
      >
        <span className="font-medium text-gray-800 truncate">
          {source.filename}
          {source.page != null && (
            <span className="ml-2 text-gray-500">p. {source.page}</span>
          )}
        </span>
        <svg
          className={`h-4 w-4 shrink-0 text-gray-400 transition-transform ${expanded ? "rotate-180" : ""}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {expanded && (
        <div className="border-t px-3 py-2 space-y-2">
          {source.snippet && (
            <p className="text-gray-600 whitespace-pre-wrap">
              {highlightTerms(source.snippet, query)}
            </p>
          )}
          {source.view_url && !anonymizedMode && (
            <a
              href={source.view_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-blue-600 hover:underline"
            >
              View PDF
              <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
              </svg>
            </a>
          )}
        </div>
      )}
    </div>
  );
}
