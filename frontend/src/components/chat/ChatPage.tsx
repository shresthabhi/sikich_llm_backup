import { useState, useEffect } from "react";
import AgentToggle from "./AgentToggle";
import AnonymizedToggle from "./AnonymizedToggle";
import MessageList from "./MessageList";
import ChatInput from "./ChatInput";
import { useAsk } from "@/hooks/useQuery";
import { useChatStore } from "@/stores/chatStore";

function NewChatButton() {
  const { messages, clearMessages } = useChatStore();

  if (messages.length === 0) return null;

  return (
    <button
      onClick={clearMessages}
      className="flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs text-gray-500 hover:bg-gray-100 hover:text-gray-700 transition-colors"
      title="Start a new chat"
    >
      <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
      </svg>
      New chat
    </button>
  );
}

function CopyConversationButton() {
  const { messages } = useChatStore();
  const [copied, setCopied] = useState(false);

  if (messages.length === 0) return null;

  const handleCopy = async () => {
    const text = messages
      .map((m) => `${m.role === "user" ? "You" : "Assistant"}: ${m.content}`)
      .join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <button
      onClick={handleCopy}
      className="flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs text-gray-500 hover:bg-gray-100 hover:text-gray-700 transition-colors"
      title="Copy full conversation"
    >
      {copied ? (
        <>
          <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
          </svg>
          Copied!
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
          Copy conversation
        </>
      )}
    </button>
  );
}

export default function ChatPage() {
  const ask = useAsk();
  const { isLoading, abortStream } = useChatStore();

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isLoading) {
        abortStream();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isLoading, abortStream]);

  return (
    <div className="mx-auto flex h-[calc(100vh-3.5rem)] max-w-3xl flex-col">
      <div className="flex items-center justify-between border-b bg-white px-4 py-2">
        <h1 className="text-sm font-semibold text-gray-700">Chat</h1>
        <div className="flex items-center gap-2">
          <NewChatButton />
          <CopyConversationButton />
          <AnonymizedToggle />
          <AgentToggle />
        </div>
      </div>

      <MessageList />

      {ask.isError && (
        <div className="mx-4 mb-2 rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
          Query failed: {ask.error?.message || "Unknown error"}.{" "}
          <button onClick={() => ask.reset()} className="font-medium underline">
            Dismiss
          </button>
        </div>
      )}

      <ChatInput onSend={(q) => ask.mutate(q)} />
    </div>
  );
}
