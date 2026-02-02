import { useChatStore } from "@/stores/chatStore";

export default function AgentToggle() {
  const { agentMode, toggleAgentMode } = useChatStore();

  return (
    <div className="flex items-center gap-3">
      <button
        onClick={toggleAgentMode}
        className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full
          border-2 border-transparent transition-colors
          ${agentMode ? "bg-blue-600" : "bg-gray-200"}`}
        role="switch"
        aria-checked={agentMode}
      >
        <span
          className={`pointer-events-none inline-block h-5 w-5 rounded-full
            bg-white shadow ring-0 transition-transform
            ${agentMode ? "translate-x-5" : "translate-x-0"}`}
        />
      </button>
      <span className="text-sm text-gray-600">
        {agentMode ? "Agent mode (multi-step reasoning)" : "Simple RAG (single search)"}
      </span>
    </div>
  );
}
