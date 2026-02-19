import { useEffect, useRef } from "react";
import { useChatStore } from "@/stores/chatStore";
import MessageBubble from "./MessageBubble";

export default function MessageList() {
  const { messages, isLoading } = useChatStore();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  if (messages.length === 0 && !isLoading) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-5 text-center">
        <img
          src="/sikich-text-logo.svg"
          alt="Sikich"
          className="h-10 opacity-80"
        />
        <div>
          <h3 className="text-sm font-medium text-gray-900">
            Welcome to Sikich Compass
          </h3>
          <p className="mt-1 text-sm text-gray-500">
            Ask a question about your documents to get started
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto px-4 py-6 space-y-4">
      {messages.map((m, idx) => {
        // Find the most recent user message before this assistant message for highlighting
        let userQuery: string | undefined;
        if (m.role === "assistant") {
          for (let i = idx - 1; i >= 0; i--) {
            if (messages[i].role === "user") {
              userQuery = messages[i].content;
              break;
            }
          }
        }
        return (
          <MessageBubble
            key={m.id}
            message={m}
            isStreaming={isLoading && m === messages[messages.length - 1] && m.role === "assistant"}
            userQuery={userQuery}
          />
        );
      })}

      <div ref={bottomRef} />
    </div>
  );
}
