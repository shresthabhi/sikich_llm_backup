import { useState, useEffect, useRef } from "react";
import Button from "@/components/ui/Button";
import type { TemplateVariable } from "@/types/api";

interface Props {
  variables: TemplateVariable[];
  currentValues: Record<string, unknown>;
  onValueChange: (variableId: string, value: string) => void;
  onGenerate: () => void;
  onGeneratePartial: () => void;
  generating: boolean;
  activeVariableId?: string | null;
  onVariableClick?: (varId: string) => void;
}

export default function VariableStatusPanel({
  variables,
  currentValues,
  onValueChange,
  onGenerate,
  onGeneratePartial,
  generating,
  activeVariableId,
  onVariableClick,
}: Props) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editValue, setEditValue] = useState("");
  const listRef = useRef<HTMLDivElement>(null);

  // Scroll active variable into view when it changes (e.g., clicked from preview)
  useEffect(() => {
    if (!activeVariableId || !listRef.current) return;
    const el = listRef.current.querySelector(
      `[data-variable-id="${activeVariableId}"]`,
    );
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [activeVariableId]);

  const filled = variables.filter((v) => currentValues[v.variable_id]);
  const requiredEmpty = variables.filter(
    (v) => v.required && !currentValues[v.variable_id],
  );
  const allRequiredFilled = requiredEmpty.length === 0;
  const progress =
    variables.length > 0 ? (filled.length / variables.length) * 100 : 0;

  const startEdit = (v: TemplateVariable) => {
    if (v.type === "conditional") return; // conditionals use toggle, not text edit
    setEditingId(v.variable_id);
    setEditValue(String(currentValues[v.variable_id] ?? ""));
  };

  const commitEdit = () => {
    if (editingId) {
      onValueChange(editingId, editValue);
      setEditingId(null);
      setEditValue("");
    }
  };

  const cancelEdit = () => {
    setEditingId(null);
    setEditValue("");
  };

  const handleCardClick = (v: TemplateVariable) => {
    onVariableClick?.(v.variable_id);
    if (!editingId || editingId !== v.variable_id) {
      startEdit(v);
    }
  };

  // ---- Type-specific input rendering ----
  const renderEditInput = (v: TemplateVariable) => {
    const baseClass =
      "flex-1 rounded border border-gray-300 px-1.5 py-0.5 text-xs focus:border-blue-500 focus:outline-none";

    switch (v.type) {
      case "date":
        return (
          <input
            autoFocus
            type="date"
            className={baseClass}
            value={editValue}
            onChange={(e) => setEditValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") commitEdit();
              if (e.key === "Escape") cancelEdit();
            }}
          />
        );

      case "number":
        return (
          <input
            autoFocus
            type="number"
            className={baseClass}
            value={editValue}
            onChange={(e) => setEditValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") commitEdit();
              if (e.key === "Escape") cancelEdit();
            }}
            placeholder={v.format_hint ?? v.prompt}
          />
        );

      case "currency":
        return (
          <div className="flex flex-1 items-center gap-0.5">
            <span className="text-xs font-medium text-gray-500">$</span>
            <input
              autoFocus
              type="number"
              step="0.01"
              className={baseClass}
              value={editValue}
              onChange={(e) => setEditValue(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") commitEdit();
                if (e.key === "Escape") cancelEdit();
              }}
              placeholder={v.format_hint ?? "0.00"}
            />
          </div>
        );

      case "choice":
        return (
          <select
            autoFocus
            className={baseClass}
            value={editValue}
            onChange={(e) => {
              setEditValue(e.target.value);
              // Auto-commit on select
              onValueChange(v.variable_id, e.target.value);
              setEditingId(null);
              setEditValue("");
            }}
          >
            <option value="">Select...</option>
            {(v.options ?? []).map((opt) => (
              <option key={opt} value={opt}>
                {opt}
              </option>
            ))}
          </select>
        );

      case "text":
        return (
          <textarea
            autoFocus
            className={`${baseClass} min-h-[40px]`}
            value={editValue}
            onChange={(e) => setEditValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape") cancelEdit();
            }}
            placeholder={v.prompt}
            rows={2}
          />
        );

      default: // string
        return (
          <input
            autoFocus
            type="text"
            className={baseClass}
            value={editValue}
            onChange={(e) => setEditValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") commitEdit();
              if (e.key === "Escape") cancelEdit();
            }}
            placeholder={v.prompt}
          />
        );
    }
  };

  // ---- Conditional variable card ----
  const renderConditional = (v: TemplateVariable) => {
    const included = String(currentValues[v.variable_id] ?? "").toLowerCase();
    const isIncluded = included === "yes" || included === "true" || included === "include";
    const isExcluded = included === "no" || included === "false" || included === "exclude";
    const isDecided = isIncluded || isExcluded;

    return (
      <div
        key={v.variable_id}
        data-variable-id={v.variable_id}
        className={`mb-1.5 rounded-lg border px-3 py-2 text-xs transition-colors cursor-pointer ${
          activeVariableId === v.variable_id ? "ring-2 ring-blue-400 " : ""
        }${
          isDecided
            ? isIncluded
              ? "border-green-200 bg-green-50"
              : "border-gray-300 bg-gray-100"
            : "border-yellow-200 bg-yellow-50"
        }`}
        onClick={() => onVariableClick?.(v.variable_id)}
      >
        <div className="flex items-start gap-2">
          <span
            className={`mt-0.5 h-2 w-2 shrink-0 rounded-full ${
              isDecided ? (isIncluded ? "bg-green-500" : "bg-gray-400") : "bg-yellow-400"
            }`}
          />
          <div className="min-w-0 flex-1">
            <span className="font-medium text-gray-800">{v.display_name}</span>

            {/* Context snippet */}
            {v.context_snippet && (
              <p className="mt-1 text-[10px] leading-relaxed text-gray-500 italic line-clamp-3">
                {v.context_snippet}
              </p>
            )}
            {!v.context_snippet && v.description && (
              <p className="mt-1 text-[10px] text-gray-500 italic">
                {v.description}
              </p>
            )}

            {/* Toggle */}
            <div
              className="mt-1.5 flex gap-1.5"
              onClick={(e) => e.stopPropagation()}
            >
              <button
                className={`rounded px-2 py-0.5 text-[10px] font-medium transition-colors ${
                  isIncluded
                    ? "bg-green-600 text-white"
                    : "bg-white border border-gray-300 text-gray-600 hover:bg-green-50"
                }`}
                onClick={() => onValueChange(v.variable_id, "yes")}
              >
                Include
              </button>
              <button
                className={`rounded px-2 py-0.5 text-[10px] font-medium transition-colors ${
                  isExcluded
                    ? "bg-gray-600 text-white"
                    : "bg-white border border-gray-300 text-gray-600 hover:bg-gray-50"
                }`}
                onClick={() => onValueChange(v.variable_id, "no")}
              >
                Exclude
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="flex h-full flex-col border-l bg-gray-50">
      {/* Header */}
      <div className="border-b px-4 py-3">
        <h3 className="text-sm font-semibold text-gray-900">Variables</h3>
        <p className="mt-1 text-xs text-gray-500">
          {filled.length} of {variables.length} filled
          {requiredEmpty.length > 0 && (
            <span className="text-red-500">
              {" "}
              ({requiredEmpty.length} required remaining)
            </span>
          )}
        </p>
        <div className="mt-2 h-1.5 w-full rounded-full bg-gray-200">
          <div
            className={`h-1.5 rounded-full transition-all ${
              allRequiredFilled ? "bg-green-500" : "bg-blue-500"
            }`}
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      {/* Variable list */}
      <div ref={listRef} className="flex-1 overflow-y-auto px-3 py-2">
        {variables.map((v) => {
          // Conditional gets its own card
          if (v.type === "conditional") return renderConditional(v);

          const val = currentValues[v.variable_id];
          const isFilled = !!val;
          const isEditing = editingId === v.variable_id;
          const isActive = activeVariableId === v.variable_id;

          return (
            <div
              key={v.variable_id}
              data-variable-id={v.variable_id}
              className={`mb-1.5 rounded-lg border px-3 py-2 text-xs transition-colors cursor-pointer ${
                isActive ? "ring-2 ring-blue-400 " : ""
              }${
                isFilled
                  ? "border-green-200 bg-green-50"
                  : v.required
                    ? "border-red-200 bg-red-50"
                    : "border-gray-200 bg-white"
              }`}
              onClick={() => handleCardClick(v)}
            >
              <div className="flex items-start gap-2">
                <span
                  className={`mt-0.5 h-2 w-2 shrink-0 rounded-full ${
                    isFilled
                      ? "bg-green-500"
                      : v.required
                        ? "bg-red-500"
                        : "bg-yellow-400"
                  }`}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-1">
                    <span className="font-medium text-gray-800 truncate">
                      {v.display_name}
                    </span>
                    <span className="shrink-0 text-[10px] text-gray-400">
                      {v.type}
                    </span>
                  </div>

                  {isEditing ? (
                    <div
                      className="mt-1 flex gap-1"
                      onClick={(e) => e.stopPropagation()}
                    >
                      {renderEditInput(v)}
                      {v.type !== "choice" && (
                        <button
                          className="rounded bg-blue-500 px-1.5 text-white hover:bg-blue-600"
                          onClick={commitEdit}
                        >
                          OK
                        </button>
                      )}
                    </div>
                  ) : isFilled ? (
                    <p
                      className="mt-0.5 text-gray-600 truncate"
                      title={String(val)}
                    >
                      {v.type === "currency" ? `$${val}` : String(val)}
                    </p>
                  ) : (
                    <p className="mt-0.5 text-gray-400 italic">Click to fill</p>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Actions */}
      <div className="border-t px-4 py-3 space-y-2">
        <Button
          className="w-full"
          onClick={onGenerate}
          disabled={!allRequiredFilled || generating}
        >
          {generating ? "Generating..." : "Generate Document"}
        </Button>
        {!allRequiredFilled && filled.length > 0 && (
          <Button
            className="w-full"
            variant="secondary"
            onClick={onGeneratePartial}
            disabled={generating}
          >
            Generate with Missing
          </Button>
        )}
      </div>
    </div>
  );
}
