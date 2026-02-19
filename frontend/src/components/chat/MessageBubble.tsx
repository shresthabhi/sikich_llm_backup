import { useState } from "react";
import type { ChatMessage } from "@/types/api";
import SourceCard from "./SourceCard";

function renderMarkdown(text: string) {
  return text
    .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, '<code class="rounded bg-gray-200 px-1 py-0.5 text-sm">$1</code>')
    .replace(/\n/g, "<br />");
}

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

export default function MessageBubble({ message, isStreaming = false, userQuery }: { message: ChatMessage; isStreaming?: boolean; userQuery?: string }) {
  const isUser = message.role === "user";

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
          <div
            className="text-sm leading-relaxed whitespace-pre-wrap break-words"
            dangerouslySetInnerHTML={{
              __html:
                renderMarkdown(message.content) +
                (isStreaming
                  ? '<span style="display:inline-block;animation:pulse 1s cubic-bezier(0.4,0,0.6,1) infinite">|</span>'
                  : ""),
            }}
          />

          {!isUser && message.sources && message.sources.length > 0 && (
            <div className="space-y-1.5 pt-2 border-t border-gray-100">
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                Sources
              </p>
              {message.sources.map((s, i) => (
                <SourceCard key={`${s.file_hash}-${i}`} source={s} query={userQuery} />
              ))}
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
