import { useState, useEffect, useRef } from "react";
import { Spinner } from "@/components/ui/Badge";
import { getTemplatePreview } from "@/api/templates";

interface Props {
  templateId: string;
  activeVariableId: string | null;
  currentValues: Record<string, unknown>;
  onPlaceholderClick?: (varId: string) => void;
}

export default function TemplatePreview({
  templateId,
  activeVariableId,
  currentValues,
  onPlaceholderClick,
}: Props) {
  const [html, setHtml] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);

  // Fetch preview HTML on mount
  useEffect(() => {
    setLoading(true);
    setError("");
    getTemplatePreview(templateId)
      .then((data) => setHtml(data.html))
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load preview"),
      )
      .finally(() => setLoading(false));
  }, [templateId]);

  // Highlight active variable + scroll into view
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    // Remove all existing highlights
    container
      .querySelectorAll(".highlighted")
      .forEach((el) => el.classList.remove("highlighted"));

    if (!activeVariableId) return;

    // Add highlight to matching placeholders
    const matches = container.querySelectorAll(
      `[data-var-id="${activeVariableId}"]`,
    );
    matches.forEach((el) => el.classList.add("highlighted"));

    // Scroll first match into view
    if (matches.length > 0) {
      matches[0].scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [activeVariableId, html]);

  // Click on placeholder in preview → notify parent to scroll sidebar
  useEffect(() => {
    const container = containerRef.current;
    if (!container || !onPlaceholderClick) return;

    const handler = (e: MouseEvent) => {
      const target = (e.target as HTMLElement).closest("[data-var-id]");
      if (target) {
        const varId = target.getAttribute("data-var-id");
        if (varId) onPlaceholderClick(varId);
      }
    };

    container.addEventListener("click", handler);
    return () => container.removeEventListener("click", handler);
  }, [html, onPlaceholderClick]);

  // Client-side replacement: show filled values in preview
  // Apply filled values to preview via DOM manipulation (after render)
  useEffect(() => {
    const container = containerRef.current;
    if (!container || !html) return;

    for (const [varId, value] of Object.entries(currentValues)) {
      if (!value) continue;

      // Table values — replace data rows in the Word table
      if (
        typeof value === "object" &&
        value !== null &&
        "headers" in (value as Record<string, unknown>) &&
        "rows" in (value as Record<string, unknown>)
      ) {
        const tbl = value as { headers: string[]; rows: string[][] };
        const wrapper = container.querySelector(
          `.preview-table-wrapper[data-var-id="${varId}"]`,
        );
        if (!wrapper) continue;
        const tableEl = wrapper.querySelector("table");
        if (!tableEl) continue;

        // Keep header row (first <tr>), remove all others
        const allRows = tableEl.querySelectorAll("tr");
        for (let i = 1; i < allRows.length; i++) {
          allRows[i].remove();
        }

        // Add user data rows
        const tbody = tableEl.querySelector("tbody") || tableEl;
        for (const rowData of tbl.rows) {
          const tr = document.createElement("tr");
          for (const cellVal of rowData) {
            const td = document.createElement("td");
            td.className = "preview-filled-cell";
            td.textContent = cellVal;
            tr.appendChild(td);
          }
          tbody.appendChild(tr);
        }
        continue;
      }

      // Simple values — update placeholder span text
      const spans = container.querySelectorAll(
        `span.placeholder[data-var-id="${varId}"]`,
      );
      const displayVal = String(value);
      spans.forEach((span) => {
        span.innerHTML = `<span class="filled-value">${displayVal}</span>`;
      });
    }
  }, [html, currentValues]);

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center">
        <Spinner />
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-red-500">
        {error}
      </div>
    );
  }

  return (
    <>
      <style>{`
        .template-preview {
          font-family: 'Open Sans', 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
          font-size: 13px;
          line-height: 1.7;
          color: #1a1a1a;
          padding: 32px 36px;
          max-width: 800px;
          margin: 0 auto;
        }
        /* Cover page */
        .template-preview .preview-coverpage {
          background: linear-gradient(135deg, #f0f4f8 0%, #e8eef4 100%);
          border: 1px solid #c8d6e0;
          border-radius: 10px;
          padding: 20px 24px;
          margin-bottom: 16px;
        }
        .template-preview .preview-textbox {
          margin: 8px 0;
          padding: 4px 0;
          font-size: 13px;
        }
        .template-preview .preview-divider {
          border: none;
          border-top: 2px solid #003b5c;
          margin: 20px 0;
        }
        /* Section headings — match the doc's dark blue Montserrat style */
        .template-preview .preview-section-heading {
          font-family: 'Montserrat', 'Segoe UI', sans-serif;
          color: #003b5c;
          font-size: 16px;
          font-weight: 700;
          margin: 24px 0 8px;
          padding-bottom: 4px;
          border-bottom: 1px solid #e0e6ec;
        }
        .template-preview .preview-heading {
          font-weight: 700;
          margin: 18px 0 6px;
        }
        .template-preview h2.preview-heading { font-size: 16px; }
        .template-preview h3.preview-heading { font-size: 14px; color: #00a499; }
        /* Body paragraphs */
        .template-preview .preview-para {
          margin: 6px 0;
        }
        .template-preview .preview-bold { font-weight: 700; }
        .template-preview .preview-italic { font-style: italic; color: #6b7280; }
        .template-preview .preview-large { font-size: 15px; }
        .template-preview .preview-small { font-size: 10px; color: #9ca3af; }
        .template-preview .preview-spacer { height: 8px; }
        /* Lists */
        .template-preview .preview-ul {
          padding-left: 24px;
          margin: 4px 0 8px;
        }
        .template-preview .preview-list {
          margin: 3px 0;
          list-style: disc;
          line-height: 1.6;
        }
        /* Table label (above the actual Word table) */
        .template-preview .preview-table-label {
          display: flex;
          align-items: center;
          gap: 6px;
          margin: 14px 0 4px;
          padding: 6px 12px;
          background: #eff6ff;
          border: 1px solid #bfdbfe;
          border-radius: 6px 6px 0 0;
          font-weight: 600;
          font-size: 12px;
          color: #1e40af;
          cursor: pointer;
          transition: all 0.2s;
        }
        .template-preview .preview-table-label.highlighted {
          background: #fee2e2;
          border-color: #dc2626;
          color: #991b1b;
        }
        /* Conditional block card */
        .template-preview .preview-conditional-block {
          margin: 12px 0;
          padding: 12px 16px;
          background: linear-gradient(135deg, #fefce8 0%, #fef9c3 100%);
          border: 1px dashed #d97706;
          border-radius: 8px;
          cursor: pointer;
          transition: all 0.2s;
        }
        .template-preview .preview-conditional-block.highlighted {
          border: 2px solid #dc2626;
          box-shadow: 0 0 0 3px rgba(220, 38, 38, 0.15);
        }
        .template-preview .preview-conditional-label {
          display: flex;
          align-items: center;
          gap: 6px;
          font-weight: 600;
          font-size: 13px;
          color: #92400e;
        }
        .template-preview .preview-conditional-desc {
          font-size: 11px;
          color: #6b7280;
          margin-top: 4px;
          line-height: 1.5;
        }
        /* Tables */
        .template-preview .preview-table-wrapper {
          margin: 4px 0 16px;
          border-radius: 8px;
          overflow: hidden;
          border: 1px solid #c0c8d0;
          box-shadow: 0 1px 3px rgba(0,0,0,0.06);
          transition: all 0.2s;
        }
        .template-preview .preview-table-wrapper.highlighted {
          border: 2px solid #dc2626;
          box-shadow: 0 0 0 3px rgba(220, 38, 38, 0.15);
        }
        .template-preview .preview-table {
          width: 100%;
          border-collapse: collapse;
          font-size: 12px;
        }
        .template-preview .preview-table th,
        .template-preview .preview-table td {
          border: 1px solid #dce3ea;
          padding: 10px 12px;
          text-align: left;
        }
        .template-preview .preview-table th {
          background: #003b5c;
          color: white;
          font-weight: 600;
          font-size: 11px;
          text-transform: uppercase;
          letter-spacing: 0.4px;
          border-color: #00507a;
        }
        .template-preview .preview-table td {
          background: #fafbfc;
        }
        .template-preview .preview-table tr:hover td {
          background: #f0f4f8;
        }
        .template-preview .preview-filled-cell {
          background: #ecfdf5;
          color: #065f46;
          font-weight: 500;
        }
        /* Placeholders — simple inline */
        .template-preview .placeholder {
          background: #fef9c3;
          border: 1px dashed #d97706;
          border-radius: 3px;
          padding: 1px 5px;
          font-family: 'SF Mono', 'Fira Code', monospace;
          font-size: 11px;
          cursor: pointer;
          transition: all 0.2s;
        }
        .template-preview .placeholder.highlighted {
          background: #fee2e2;
          border: 2px solid #dc2626;
          box-shadow: 0 0 0 3px rgba(220, 38, 38, 0.15);
          animation: pulse-highlight 1s ease-in-out;
        }
        /* Multi-paragraph placeholder start/end markers */
        .template-preview .placeholder-multiline-start,
        .template-preview .placeholder-multiline-end {
          display: block;
          background: #eff6ff;
          border: 1px dashed #3b82f6;
          border-radius: 4px;
          padding: 6px 10px;
          margin: 4px 0;
          font-size: 11px;
          white-space: pre-wrap;
          color: #1e40af;
        }
        .template-preview .placeholder-multiline-start.highlighted,
        .template-preview .placeholder-multiline-end.highlighted {
          background: #fee2e2;
          border: 2px solid #dc2626;
        }
        @keyframes pulse-highlight {
          0% { box-shadow: 0 0 0 0 rgba(220, 38, 38, 0.4); }
          70% { box-shadow: 0 0 0 6px rgba(220, 38, 38, 0); }
          100% { box-shadow: 0 0 0 3px rgba(220, 38, 38, 0.15); }
        }
        .template-preview .placeholder .filled-value {
          font-family: inherit;
          font-weight: 600;
          color: #059669;
        }
      `}</style>
      <div
        ref={containerRef}
        className="template-preview h-full overflow-y-auto bg-white"
        dangerouslySetInnerHTML={{ __html: html }}
      />
    </>
  );
}
