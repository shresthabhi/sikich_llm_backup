import { memo, useMemo, useState } from "react";
import type { ChatMessage, SourceItem } from "@/types/api";
import SourceCard from "./SourceCard";
import MarkdownRenderer from "./MarkdownRenderer";
import AgentSteps from "./AgentSteps";
import { useStreamingText } from "@/hooks/useStreamingText";

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // fallback
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <button
      onClick={handleCopy}
      className="flex items-center gap-1 text-xs text-gray-400 hover:text-gray-600 transition-colors"
      title="Copy to clipboard"
    >
      {copied ? (
        <>
          <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
          </svg>
          Copied
        </>
      ) : (
        <>
          <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"
            />
          </svg>
          Copy
        </>
      )}
    </button>
  );
}

interface PartitionedSources {
  cited: Array<{ src: SourceItem; idx: number }>;
  all: Array<{ src: SourceItem; idx: number }>;
}

function partitionSources(
  sources: SourceItem[] | undefined,
  citedIndices: number[] | undefined,
): PartitionedSources {
  const all = (sources ?? []).map((src, i) => ({
    src,
    idx: src.source_index ?? i + 1,
  }));
  if (!citedIndices || citedIndices.length === 0) {
    return { cited: [], all };
  }
  const citedSet = new Set(citedIndices);
  const cited = all.filter(({ idx }) => citedSet.has(idx));
  return { cited, all };
}

interface MessageBubbleProps {
  message: ChatMessage;
  isStreaming?: boolean;
  userQuery?: string;
}

function MessageBubbleImpl({
  message,
  isStreaming = false,
  userQuery,
}: MessageBubbleProps) {
  const isUser = message.role === "user";
  const [showAll, setShowAll] = useState(false);
  // DOM-direct streaming ref: bypass React reconciliation during token stream
  // so the per-frame work stays minimal on high-refresh displays.
  const streamingTextRef = useStreamingText(message.content, isStreaming && !isUser);

  const { cited, all } = useMemo(
    () => partitionSources(message.sources, message.cited_indices),
    [message.sources, message.cited_indices],
  );

  const hasCited = cited.length > 0;
  const hasAll = all.length > 0;

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div className="max-w-[80%] space-y-1">
        <div
          className={`space-y-2 rounded-2xl px-4 py-3 ${
            isUser
              ? "bg-blue-600 text-white"
              : "bg-white text-gray-800 border shadow-sm"
          }`}
        >
          {isUser ? (
            <div className="text-sm leading-relaxed whitespace-pre-wrap break-words">
              {message.content}
            </div>
          ) : (
            <>
              {message.steps && message.steps.length > 0 && (
                <AgentSteps
                  steps={message.steps}
                  isStreaming={isStreaming && !message.content}
                />
              )}
              {isStreaming ? (
                // DOM-direct streaming: useStreamingText writes textContent on
                // the ref'd <div>, bypassing React reconciliation per token so
                // the per-frame budget stays small even on long answers.
                // Citation chips + markdown render after isStreaming flips false.
                <div className="streaming-text-wrap">
                  <div
                    ref={streamingTextRef}
                    className="text-sm leading-relaxed whitespace-pre-wrap break-words"
                  />
                  <span className="inline-block animate-pulse streaming-cursor">|</span>
                </div>
              ) : (
                <MarkdownRenderer
                  content={message.content}
                  isStreaming={false}
                  citedIndices={message.cited_indices}
                  scopeId={message.id}
                />
              )}
            </>
          )}

          {!isUser && hasCited && (
            <div className="space-y-1.5 pt-2 border-t border-gray-100">
              <p className="text-xs font-medium text-blue-600 uppercase tracking-wide">
                Cited in answer
              </p>
              {cited.map(({ src, idx }) => (
                <SourceCard
                  key={`cited-${src.file_hash}-${idx}`}
                  source={src}
                  query={userQuery}
                  domId={`source-${message.id}-${idx}`}
                  badge={String(idx)}
                />
              ))}
            </div>
          )}

          {!isUser && hasAll && (
            <div className="space-y-1.5 pt-2 border-t border-gray-100">
              <button
                type="button"
                onClick={() => setShowAll((v) => !v)}
                className="flex items-center justify-between w-full text-left"
              >
                <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                  {hasCited
                    ? `All retrieved sources (${all.length})`
                    : `Sources (${all.length})`}
                </p>
                <svg
                  className={`h-3.5 w-3.5 text-gray-400 transition-transform ${
                    showAll || !hasCited ? "rotate-180" : ""
                  }`}
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M19 9l-7 7-7-7"
                  />
                </svg>
              </button>
              {(showAll || !hasCited) &&
                all.map(({ src, idx }) => {
                  const isCited = message.cited_indices?.includes(idx) ?? false;
                  // Cited entries already have domId in the top panel; avoid duplicate IDs.
                  return (
                    <SourceCard
                      key={`all-${src.file_hash}-${idx}`}
                      source={src}
                      query={userQuery}
                      domId={hasCited ? undefined : `source-${message.id}-${idx}`}
                      badge={String(idx)}
                      variant={isCited ? "default" : "muted"}
                    />
                  );
                })}
            </div>
          )}
        </div>

        {/* Copy button below assistant bubbles (only when not streaming) */}
        {!isUser && !isStreaming && message.content && (
          <div className="pl-1">
            <CopyButton text={message.content} />
          </div>
        )}
      </div>
    </div>
  );
}

/** Custom equality so prior (non-streaming) bubbles skip re-render when only the
 *  tail streaming bubble's content changes. We compare the fields that actually
 *  affect visual output; deep-comparing markdown content would defeat the point. */
function arePropsEqual(prev: MessageBubbleProps, next: MessageBubbleProps): boolean {
  if (prev.isStreaming !== next.isStreaming) return false;
  if (prev.userQuery !== next.userQuery) return false;
  const a = prev.message;
  const b = next.message;
  if (a === b) return true;
  if (a.id !== b.id) return false;
  if (a.content !== b.content) return false;
  if (a.isPlaceholder !== b.isPlaceholder) return false;
  if ((a.sources?.length ?? 0) !== (b.sources?.length ?? 0)) return false;
  if ((a.cited_indices?.length ?? 0) !== (b.cited_indices?.length ?? 0)) return false;
  if ((a.steps?.length ?? 0) !== (b.steps?.length ?? 0)) return false;
  return true;
}

const MessageBubble = memo(MessageBubbleImpl, arePropsEqual);
export default MessageBubble;
