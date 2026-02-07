import { useEffect, useRef } from "react";
import { useChatStore } from "@/stores/chatStore";
import MessageBubble from "./MessageBubble";
import EmptyState from "@/components/ui/EmptyState";

export default function MessageList() {
  const { messages, isLoading } = useChatStore();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  if (messages.length === 0 && !isLoading) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <EmptyState
          icon="chat"
          title="Start a conversation"
          description="Ask a question about your documents"
        />
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto px-4 py-6 space-y-4">
      {messages.map((m) => (
        <MessageBubble key={m.id} message={m} isStreaming={isLoading && m === messages[messages.length - 1] && m.role === "assistant"} />
      ))}

      <div ref={bottomRef} />
    </div>
  );
}
