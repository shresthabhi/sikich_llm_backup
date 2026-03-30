import { useChatStore } from "@/stores/chatStore";

export default function AgentToggle() {
  const { agentMode, toggleAgentMode } = useChatStore();

  return (
    <button
      onClick={toggleAgentMode}
      className={`flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition-colors ${
        agentMode
          ? "bg-blue-100 text-blue-700 ring-1 ring-blue-300"
          : "bg-gray-100 text-gray-500 hover:bg-gray-200"
      }`}
      title={agentMode ? "Switch to simple RAG" : "Switch to agent mode"}
    >
      {agentMode ? (
        <>
          <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
              d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
          </svg>
          Agent
        </>
      ) : (
        <>
          <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
              d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          Simple RAG
        </>
      )}
    </button>
  );
}
