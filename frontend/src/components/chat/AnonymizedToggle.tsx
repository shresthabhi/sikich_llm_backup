import { useChatStore } from "@/stores/chatStore";

export default function AnonymizedToggle() {
  const { anonymizedMode, toggleAnonymizedMode } = useChatStore();

  return (
    <button
      onClick={toggleAnonymizedMode}
      className={`flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition-colors ${
        anonymizedMode
          ? "bg-amber-100 text-amber-700 ring-1 ring-amber-300"
          : "bg-gray-100 text-gray-500 hover:bg-gray-200"
      }`}
      title={anonymizedMode ? "Switch to full access mode" : "Switch to anonymized mode"}
    >
      {anonymizedMode ? (
        <>
          <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
              d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
          </svg>
          Anonymized
        </>
      ) : (
        <>
          <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
              d="M8 11V7a4 4 0 118 0m-4 8v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2z" />
          </svg>
          Full Access
        </>
      )}
    </button>
  );
}
