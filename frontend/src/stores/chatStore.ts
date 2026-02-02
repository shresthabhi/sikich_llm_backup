import { create } from "zustand";
import type { ChatMessage, SourceItem } from "@/types/api";

interface ChatState {
  messages: ChatMessage[];
  agentMode: boolean;
  isLoading: boolean;

  toggleAgentMode: () => void;
  addUserMessage: (content: string) => void;
  addAssistantMessage: (content: string, sources?: SourceItem[]) => void;
  setLoading: (v: boolean) => void;
  clearMessages: () => void;
}

let nextId = 0;
const makeId = () => `msg-${++nextId}-${Date.now()}`;

export const useChatStore = create<ChatState>((set) => ({
  messages: [],
  agentMode: true,
  isLoading: false,

  toggleAgentMode: () => set((s) => ({ agentMode: !s.agentMode })),

  addUserMessage: (content) =>
    set((s) => ({
      messages: [
        ...s.messages,
        { id: makeId(), role: "user", content, timestamp: Date.now() },
      ],
    })),

  addAssistantMessage: (content, sources) =>
    set((s) => ({
      messages: [
        ...s.messages,
        {
          id: makeId(),
          role: "assistant",
          content,
          sources,
          timestamp: Date.now(),
        },
      ],
    })),

  setLoading: (isLoading) => set({ isLoading }),
  clearMessages: () => set({ messages: [] }),
}));
