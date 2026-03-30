import { create } from "zustand";
import type { ChatMessage, SourceItem, AgentStep } from "@/types/api";

interface ChatState {
  messages: ChatMessage[];
  agentMode: boolean;
  anonymizedMode: boolean;
  isLoading: boolean;
  abortController: AbortController | null;

  toggleAgentMode: () => void;
  toggleAnonymizedMode: () => void;
  addUserMessage: (content: string) => void;
  addAssistantMessage: (content: string, sources?: SourceItem[]) => void;
  /** Start a new streaming assistant message (returns the message id). */
  startStreamingMessage: () => string;
  /** Append a token to the currently-streaming message. */
  appendToken: (id: string, token: string) => void;
  /** Finalize a streaming message with sources. */
  finalizeStream: (id: string, sources?: SourceItem[]) => void;
  /** Append an agent step to a streaming message. */
  addStep: (id: string, step: AgentStep) => void;
  setLoading: (v: boolean) => void;
  setAbortController: (ctrl: AbortController | null) => void;
  /** Abort the in-flight stream and clear the controller. */
  abortStream: () => void;
  clearMessages: () => void;
}

let nextId = 0;
const makeId = () => `msg-${++nextId}-${Date.now()}`;

export const useChatStore = create<ChatState>((set, get) => ({
  messages: [],
  agentMode: true,
  anonymizedMode: false,
  isLoading: false,
  abortController: null,

  toggleAgentMode: () => set((s) => ({ agentMode: !s.agentMode })),
  toggleAnonymizedMode: () => set((s) => ({ anonymizedMode: !s.anonymizedMode })),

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

  startStreamingMessage: () => {
    const id = makeId();
    set((s) => ({
      messages: [
        ...s.messages,
        { id, role: "assistant", content: "", timestamp: Date.now() },
      ],
    }));
    return id;
  },

  appendToken: (id, token) =>
    set((s) => ({
      messages: s.messages.map((m) =>
        m.id === id ? { ...m, content: m.content + token } : m,
      ),
    })),

  finalizeStream: (id, sources) =>
    set((s) => ({
      messages: s.messages.map((m) =>
        m.id === id ? { ...m, sources } : m,
      ),
    })),

  addStep: (id, step) =>
    set((s) => ({
      messages: s.messages.map((m) =>
        m.id === id ? { ...m, steps: [...(m.steps ?? []), step] } : m,
      ),
    })),

  setLoading: (isLoading) => set({ isLoading }),

  setAbortController: (ctrl) => set({ abortController: ctrl }),

  abortStream: () =>
    set((s) => {
      s.abortController?.abort();
      return { abortController: null };
    }),

  clearMessages: () => {
    get().abortStream();
    set({ messages: [] });
  },
}));
