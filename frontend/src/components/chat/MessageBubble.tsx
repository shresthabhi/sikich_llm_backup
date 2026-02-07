import type { ChatMessage } from "@/types/api";
import SourceCard from "./SourceCard";

function renderMarkdown(text: string) {
  return text
    .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, '<code class="rounded bg-gray-200 px-1 py-0.5 text-sm">$1</code>')
    .replace(/\n/g, "<br />");
}

export default function MessageBubble({ message, isStreaming = false }: { message: ChatMessage; isStreaming?: boolean }) {
  const isUser = message.role === "user";

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[80%] space-y-2 rounded-2xl px-4 py-3 ${
          isUser
            ? "bg-blue-600 text-white"
            : "bg-white text-gray-800 border shadow-sm"
        }`}
      >
        <div
          className="text-sm leading-relaxed whitespace-pre-wrap break-words"
          dangerouslySetInnerHTML={{
            __html: renderMarkdown(message.content) + (isStreaming ? '<span class="animate-pulse">|</span>' : ""),
          }}
        />

        {!isUser && message.sources && message.sources.length > 0 && (
          <div className="space-y-1.5 pt-2 border-t border-gray-100">
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
              Sources
            </p>
            {message.sources.map((s, i) => (
              <SourceCard key={`${s.file_hash}-${i}`} source={s} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
