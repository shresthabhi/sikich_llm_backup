import AgentToggle from "./AgentToggle";
import MessageList from "./MessageList";
import ChatInput from "./ChatInput";
import { useAsk } from "@/hooks/useQuery";

export default function ChatPage() {
  const ask = useAsk();

  return (
    <div className="mx-auto flex h-[calc(100vh-3.5rem)] max-w-3xl flex-col">
      <div className="flex items-center justify-between border-b bg-white px-4 py-2">
        <h1 className="text-sm font-semibold text-gray-700">Chat</h1>
        <AgentToggle />
      </div>

      <MessageList />
      <ChatInput onSend={(q) => ask.mutate(q)} />
    </div>
  );
}
