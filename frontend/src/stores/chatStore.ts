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
  addAssistantMessage: (
    content: string,
    sources?: SourceItem[],
    citedIndices?: number[],
  ) => void;
  /** Start a new streaming assistant message (returns the message id).
   *  Optional placeholder shown until the first token/patch arrives — used in
   *  anonymized mode where tokens are suppressed server-side and we wait for
   *  the full redacted answer_patch. */
  startStreamingMessage: (placeholder?: string) => string;
  /** Append a token to the currently-streaming message. */
  appendToken: (id: string, token: string) => void;
  /** Finalize a streaming message with sources. */
  finalizeStream: (id: string, sources?: SourceItem[]) => void;
  /** Append an agent step to a streaming message. */
  addStep: (id: string, step: AgentStep) => void;
  /** Replace the full content of a message (used for anonymized answer_patch). */
  patchMessageContent: (id: string, content: string) => void;
  /** Update the cited_indices subset (1-based) on a streaming message. */
  setCitedIndices: (id: string, citedIndices: number[]) => void;
  setLoading: (v: boolean) => void;
  setAbortController: (ctrl: AbortController | null) => void;
  /** Abort the in-flight stream and clear the controller. */
  abortStream: () => void;
  clearMessages: () => void;
}

let nextId = 0;
const makeId = () => `msg-${++nextId}-${Date.now()}`;

// --- Token batching (rAF) ---
// LLM tokens arrive every ~5-50ms. Setting state per token forces React to do a
// full reconciliation pass per token, which on long answers dominates render
// cost. We instead collect tokens in a per-message buffer and flush them once
// per animation frame (~16ms @ 60Hz), producing at most one render per frame.
type PendingTokens = Map<string, string>;
const pendingTokens: PendingTokens = new Map();
let rafHandle: number | null = null;

function scheduleFlush(applyBuffered: (chunks: Array<[string, string]>) => void) {
  if (rafHandle !== null) return;
  rafHandle = requestAnimationFrame(() => {
    rafHandle = null;
    if (pendingTokens.size === 0) return;
    const batch: Array<[string, string]> = Array.from(pendingTokens.entries());
    pendingTokens.clear();
    applyBuffered(batch);
  });
}

function flushPendingNow(applyBuffered: (chunks: Array<[string, string]>) => void) {
  if (rafHandle !== null) {
    cancelAnimationFrame(rafHandle);
    rafHandle = null;
  }
  if (pendingTokens.size === 0) return;
  const batch: Array<[string, string]> = Array.from(pendingTokens.entries());
  pendingTokens.clear();
  applyBuffered(batch);
}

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

  addAssistantMessage: (content, sources, citedIndices) =>
    set((s) => ({
      messages: [
        ...s.messages,
        {
          id: makeId(),
          role: "assistant",
          content,
          sources,
          cited_indices: citedIndices,
          timestamp: Date.now(),
        },
      ],
    })),

  startStreamingMessage: (placeholder = "") => {
    const id = makeId();
    set((s) => ({
      messages: [
        ...s.messages,
        {
          id,
          role: "assistant",
          content: placeholder,
          // Mark as placeholder so first append/patch replaces (not concatenates)
          isPlaceholder: placeholder !== "",
          timestamp: Date.now(),
        },
      ],
    }));
    return id;
  },

  appendToken: (id, token) => {
    // Coalesce tokens into a per-message buffer; flush once per animation frame.
    pendingTokens.set(id, (pendingTokens.get(id) ?? "") + token);
    scheduleFlush((batch) => {
      set((s) => {
        const updates = new Map(batch);
        if (updates.size === 0) return {} as Partial<ChatState>;
        let mutated = false;
        const next = s.messages.map((m) => {
          const add = updates.get(m.id);
          if (add === undefined) return m;
          mutated = true;
          if (m.isPlaceholder) {
            return { ...m, content: add, isPlaceholder: false };
          }
          return { ...m, content: m.content + add };
        });
        return mutated ? { messages: next } : ({} as Partial<ChatState>);
      });
    });
  },

  finalizeStream: (id, sources) => {
    // Flush any tokens still in the buffer for this message before attaching
    // sources so the final content is consistent with what the user sees.
    flushPendingNow((batch) => {
      set((s) => {
        const updates = new Map(batch);
        const next = s.messages.map((m) => {
          const add = updates.get(m.id);
          if (add === undefined) return m;
          if (m.isPlaceholder) {
            return { ...m, content: add, isPlaceholder: false };
          }
          return { ...m, content: m.content + add };
        });
        return { messages: next };
      });
    });
    set((s) => ({
      messages: s.messages.map((m) => (m.id === id ? { ...m, sources } : m)),
    }));
  },

  addStep: (id, step) =>
    set((s) => ({
      messages: s.messages.map((m) =>
        m.id === id ? { ...m, steps: [...(m.steps ?? []), step] } : m,
      ),
    })),

  patchMessageContent: (id, content) =>
    set((s) => ({
      messages: s.messages.map((m) =>
        m.id === id ? { ...m, content, isPlaceholder: false } : m,
      ),
    })),

  setCitedIndices: (id, citedIndices) =>
    set((s) => ({
      messages: s.messages.map((m) =>
        m.id === id ? { ...m, cited_indices: citedIndices } : m,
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
