import { create } from "zustand";
import type {
  TemplateMeta,
  TemplateDetail,
  DeckMeta,
  PresentationMessage,
} from "@/types/presentations";

interface PresentationState {
  /* Templates */
  templates: TemplateMeta[];
  selectedTemplateId: string | null;
  templateDetail: TemplateDetail | null;

  /* Deck / Canvas */
  deckId: string | null;
  deck: DeckMeta | null;
  activeSlideIndex: number;
  canvasOpen: boolean;

  /* Chat */
  messages: PresentationMessage[];
  isGenerating: boolean;

  /* Actions – templates */
  setTemplates: (t: TemplateMeta[]) => void;
  setSelectedTemplate: (id: string | null) => void;
  setTemplateDetail: (d: TemplateDetail | null) => void;

  /* Actions – canvas */
  openCanvas: () => void;
  closeCanvas: () => void;
  setActiveSlideIndex: (i: number) => void;

  /* Actions – deck */
  setDeckId: (id: string | null) => void;
  setDeck: (d: DeckMeta | null) => void;

  /* Actions – chat */
  addMessage: (msg: Omit<PresentationMessage, "id" | "timestamp">) => void;
  updateLastAssistant: (content: string, type?: PresentationMessage["type"]) => void;
  setIsGenerating: (v: boolean) => void;
  clearChat: () => void;
  resetAll: () => void;
}

let nextId = 0;
const makeId = () => `pmsg-${++nextId}-${Date.now()}`;

export const usePresentationStore = create<PresentationState>((set) => ({
  templates: [],
  selectedTemplateId: null,
  templateDetail: null,
  deckId: null,
  deck: null,
  activeSlideIndex: 0,
  canvasOpen: false,
  messages: [],
  isGenerating: false,

  setTemplates: (templates) => set({ templates }),
  setSelectedTemplate: (id) => set({ selectedTemplateId: id }),
  setTemplateDetail: (d) => set({ templateDetail: d }),

  openCanvas: () => set({ canvasOpen: true }),
  closeCanvas: () => set({ canvasOpen: false }),
  setActiveSlideIndex: (i) => set({ activeSlideIndex: i }),

  setDeckId: (id) => set({ deckId: id }),
  setDeck: (d) => set({ deck: d }),

  addMessage: (msg) =>
    set((s) => ({
      messages: [
        ...s.messages,
        { ...msg, id: makeId(), timestamp: Date.now() },
      ],
    })),

  updateLastAssistant: (content, type?) =>
    set((s: PresentationState) => {
      const msgs = [...s.messages];
      for (let i = msgs.length - 1; i >= 0; i--) {
        if (msgs[i].role === "assistant") {
          msgs[i] = { ...msgs[i], content, type: type ?? "text" };
          break;
        }
      }
      return { messages: msgs };
    }),

  setIsGenerating: (isGenerating) => set({ isGenerating }),

  clearChat: () =>
    set({
      messages: [],
      selectedTemplateId: null,
      templateDetail: null,
      deckId: null,
      deck: null,
      canvasOpen: false,
      activeSlideIndex: 0,
      isGenerating: false,
    }),

  resetAll: () =>
    set({
      templates: [],
      selectedTemplateId: null,
      templateDetail: null,
      deckId: null,
      deck: null,
      activeSlideIndex: 0,
      canvasOpen: false,
      messages: [],
      isGenerating: false,
    }),
}));
