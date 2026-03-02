import React, { useState } from "react";
import type { AgentStep } from "@/types/api";

/* ── Step icon colors by type ──────────────────────────── */

const STEP_STYLES: Record<string, { bg: string; text: string; label: string }> = {
  classification: { bg: "bg-purple-100", text: "text-purple-700", label: "Classified" },
  tool_call: { bg: "bg-blue-100", text: "text-blue-700", label: "Tool Call" },
  tool_result: { bg: "bg-green-100", text: "text-green-700", label: "Tool Result" },
  thinking: { bg: "bg-amber-100", text: "text-amber-700", label: "Thinking" },
  error: { bg: "bg-red-100", text: "text-red-700", label: "Error" },
};

/* ── Icons ─────────────────────────────────────────────── */

function ClassificationIcon() {
  return (
    <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M7 7h.01M7 3h5c.512 0 1.024.195 1.414.586l7 7a2 2 0 010 2.828l-7 7a2 2 0 01-2.828 0l-7-7A2 2 0 013 12V7a4 4 0 014-4z" />
    </svg>
  );
}

function ToolCallIcon() {
  return (
    <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.066 2.573c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.573 1.066c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.066-2.573c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
      <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
    </svg>
  );
}

function ToolResultIcon() {
  return (
    <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>
  );
}

function ErrorIcon() {
  return (
    <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L4.082 16.5c-.77.833.192 2.5 1.732 2.5z" />
    </svg>
  );
}

function ChevronIcon({ expanded }: { expanded: boolean }) {
  return (
    <svg
      className={`h-3.5 w-3.5 transition-transform ${expanded ? "rotate-90" : ""}`}
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth={2}
    >
      <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
    </svg>
  );
}

const STEP_ICONS: Record<string, () => React.ReactElement> = {
  classification: ClassificationIcon,
  tool_call: ToolCallIcon,
  tool_result: ToolResultIcon,
  thinking: ToolCallIcon,
  error: ErrorIcon,
};

/* ── Step label builder ────────────────────────────────── */

function stepLabel(step: AgentStep): string {
  switch (step.type) {
    case "classification":
      return `Query: ${(step.categories ?? []).join(", ") || "general"}`;
    case "tool_call":
      return `Calling ${step.tool_name ?? "tool"}`;
    case "tool_result":
      return `${step.tool_name ?? "Tool"} returned${step.duration_ms != null ? ` (${step.duration_ms}ms)` : ""}`;
    case "thinking":
      return "Thinking...";
    case "error":
      return `Error: ${step.error_message ?? "unknown"}`;
    default:
      return step.type;
  }
}

/* ── Single step row ───────────────────────────────────── */

function StepRow({ step }: { step: AgentStep }) {
  const [expanded, setExpanded] = useState(false);
  const style = STEP_STYLES[step.type] ?? STEP_STYLES.thinking;
  const Icon = STEP_ICONS[step.type] ?? ToolCallIcon;

  const hasDetail =
    (step.type === "tool_call" && step.tool_args) ||
    (step.type === "tool_result" && (step.result_summary || step.result_full)) ||
    (step.type === "classification" && step.tools_selected && step.tools_selected.length > 0) ||
    (step.type === "thinking" && step.thinking_text) ||
    (step.type === "error" && step.error_message);

  return (
    <div className="relative pl-4">
      {/* Timeline dot */}
      <div className={`absolute left-0 top-1.5 h-2 w-2 rounded-full ${style.bg} ring-2 ring-white`} />

      <button
        onClick={() => hasDetail && setExpanded(!expanded)}
        className={`flex w-full items-center gap-2 text-left text-xs py-1 ${
          hasDetail ? "cursor-pointer hover:bg-gray-50 rounded" : "cursor-default"
        }`}
      >
        <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium ${style.bg} ${style.text}`}>
          <Icon />
          {style.label}
        </span>
        <span className="text-gray-600 truncate flex-1">{stepLabel(step)}</span>
        {hasDetail && (
          <span className="text-gray-400 flex-shrink-0">
            <ChevronIcon expanded={expanded} />
          </span>
        )}
      </button>

      {expanded && (
        <div className="ml-2 mt-1 mb-2 rounded bg-gray-50 p-2 text-xs text-gray-600 overflow-auto max-h-48">
          {step.type === "classification" && step.tools_selected && (
            <div>
              <span className="font-medium">Tools selected:</span>{" "}
              {step.tools_selected.join(", ")}
            </div>
          )}
          {step.type === "tool_call" && step.tool_args && (
            <pre className="whitespace-pre-wrap break-words">
              {JSON.stringify(step.tool_args, null, 2)}
            </pre>
          )}
          {step.type === "tool_result" && (
            <pre className="whitespace-pre-wrap break-words">
              {step.result_full ?? step.result_summary}
            </pre>
          )}
          {step.type === "thinking" && (
            <p className="whitespace-pre-wrap">{step.thinking_text}</p>
          )}
          {step.type === "error" && (
            <p className="text-red-600">{step.error_message}</p>
          )}
        </div>
      )}
    </div>
  );
}

/* ── Main component ────────────────────────────────────── */

export default function AgentSteps({
  steps,
  isStreaming,
}: {
  steps: AgentStep[];
  isStreaming: boolean;
}) {
  const [collapsed, setCollapsed] = useState(false);

  if (steps.length === 0) return null;

  return (
    <div className="mb-2">
      <button
        onClick={() => setCollapsed(!collapsed)}
        className="flex items-center gap-2 text-xs font-medium text-gray-500 hover:text-gray-700 transition-colors w-full"
      >
        {isStreaming && (
          <span className="relative flex h-2 w-2">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75" />
            <span className="relative inline-flex rounded-full h-2 w-2 bg-blue-500" />
          </span>
        )}
        <span>
          {isStreaming
            ? `Working... (${steps.length} step${steps.length !== 1 ? "s" : ""})`
            : `Completed in ${steps.length} step${steps.length !== 1 ? "s" : ""}`}
        </span>
        <ChevronIcon expanded={!collapsed} />
      </button>

      {!collapsed && (
        <div className="mt-1.5 border-l-2 border-gray-200 space-y-0.5">
          {steps.map((step, i) => (
            <StepRow key={`${step.type}-${i}`} step={step} />
          ))}
        </div>
      )}
    </div>
  );
}
