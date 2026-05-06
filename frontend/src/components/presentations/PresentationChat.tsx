import { useState, useRef, useEffect, type FormEvent } from "react";
import { usePresentationStore } from "@/stores/presentationStore";
import {
  listTemplates,
  getTemplate,
  generatePresentation,
  modifyPresentation,
  applyModifications,
  getDeck,
} from "@/api/presentations";
import TemplatePicker from "./TemplatePicker";
import type { PresentationMessage, PreviewStep } from "@/types/presentations";

interface ChatProps {
  onOpenTemplateManager?: () => void;
}

export default function PresentationChat({ onOpenTemplateManager }: ChatProps) {
  const [input, setInput] = useState("");
  const [textareaHeight, setTextareaHeight] = useState(72); // 3 rows default
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const initRef = useRef(false);
  const dragRef = useRef<{ startY: number; startH: number } | null>(null);

  const {
    templates,
    selectedTemplateId,
    templateDetail,
    deckId,
    deck,
    activeSlideIndex,
    messages,
    isGenerating,
    setTemplates,
    setSelectedTemplate,
    setTemplateDetail,
    setDeckId,
    setDeck,
    setActiveSlideIndex,
    openCanvas,
    addMessage,
    updateLastAssistant,
    setIsGenerating,
    setAffectedSlides,
    clearAffectedSlides,
    incrementPreviewVersion,
    pendingPreview,
    setPendingPreview,
    clearPendingPreview,
    clearChat,
  } = usePresentationStore();

  // Auto-scroll on new messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Load templates on mount + welcome message
  useEffect(() => {
    if (initRef.current) return;
    initRef.current = true;

    (async () => {
      try {
        const tmpl = await listTemplates();
        setTemplates(tmpl);
      } catch {}

      addMessage({
        role: "assistant",
        content:
          "Hi! I can create presentations for you. Click **Templates** to pick a template, then paste your content here and I'll generate the slides.",
        type: "text",
      });
    })();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // When template is selected externally (from TemplateManager), show confirmation in chat
  const prevTemplateRef = useRef<string | null>(null);
  useEffect(() => {
    if (
      selectedTemplateId &&
      selectedTemplateId !== prevTemplateRef.current &&
      templateDetail
    ) {
      prevTemplateRef.current = selectedTemplateId;

      const slideList = templateDetail.slide_types
        .slice(0, 5)
        .map((s) => `• **${s.display_name}** — ${s.best_for}`)
        .join("\n");
      const more =
        templateDetail.slide_types.length > 5
          ? `\n• ...and ${templateDetail.slide_types.length - 5} more`
          : "";

      addMessage({
        role: "assistant",
        content: `Template **"${templateDetail.template_name}"** selected (${templateDetail.total_slides} slide types):\n\n${slideList}${more}\n\nNow paste your content — project details, scope, deliverables, anything you want in the deck. I'll figure out which slides to use and generate everything.`,
        type: "text",
      });
    }
  }, [selectedTemplateId, templateDetail, addMessage]);

  // ── Template selection from inline picker ──────────────────────

  const handleSelectTemplate = async (templateId: string) => {
    setSelectedTemplate(templateId);
    const tmpl = templates.find((t) => t.template_id === templateId);

    addMessage({
      role: "user",
      content: `Use the "${tmpl?.name ?? templateId}" template.`,
      type: "text",
    });

    try {
      const detail = await getTemplate(templateId);
      setTemplateDetail(detail);
    } catch {
      addMessage({
        role: "assistant",
        content: "Template selected. Now paste your content.",
        type: "text",
      });
    }
  };

  // ── Generate slides ────────────────────────────────────────────

  const handleGenerate = async (content: string) => {
    if (!selectedTemplateId) return;

    setIsGenerating(true);
    addMessage({
      role: "assistant",
      content: "Starting...",
      type: "generation_progress",
    });

    try {
      let generatedDeckId: string | null = null;
      const steps: string[] = [];

      await generatePresentation(
        selectedTemplateId,
        content,
        "",
        {
          onStep: (_step, message) => {
            steps.push(`✓ ${message}`);
            const progress = steps.join("\n");
            updateLastAssistant(progress, "generation_progress");
          },
          onSlide: (index, _slideType, displayName) => {
            const progress = [...steps, `  Slide ${index + 1}: ${displayName}`].join("\n");
            updateLastAssistant(progress, "generation_progress");
          },
          onDone: (id) => {
            generatedDeckId = id;
          },
          onError: (error) => {
            updateLastAssistant(`Error: ${error}`);
          },
        },
      );

      if (generatedDeckId) {
        setDeckId(generatedDeckId);
        const deckData = await getDeck(generatedDeckId);
        setDeck(deckData);
        setActiveSlideIndex(0);
        openCanvas();

        const slideList = deckData.slides
          .map(
            (s, i) =>
              `${i + 1}. **${s.display_name || s.slide_type}** — ${s.content_preview || ""}`,
          )
          .join("\n");

        updateLastAssistant(
          `Done! Your presentation has **${deckData.total_slides} slides**:\n\n${slideList}\n\nBrowse the slides on the right, or tell me what to change.`,
        );
      }
    } catch (err: any) {
      if (err?.name === "AbortError") return;
      updateLastAssistant(
        `Something went wrong: ${err?.message ?? "Unknown error"}. Please try again.`,
      );
    } finally {
      setIsGenerating(false);
    }
  };

  // ── Modify existing deck ────────────────────────────────────────

  const handleModify = async (message: string) => {
    if (!deckId) return;

    setIsGenerating(true);
    addMessage({
      role: "assistant",
      content: "Understanding your request...",
      type: "modification_progress",
    });

    try {
      let description = "";
      let affected: number[] = [];
      let isPreview = false;
      let previewSteps: PreviewStep[] | undefined;

      const history = messages
        .filter((m) => m.type === "text" || m.type === undefined)
        .slice(-10)
        .map((m) => ({ role: m.role, content: m.content }));

      await modifyPresentation(
        deckId,
        message,
        activeSlideIndex,
        history,
        {
          onStep: (_step, msg) => {
            updateLastAssistant(msg, "modification_progress");
          },
          onDone: (_id, desc, affectedSlides, preview, steps) => {
            description = desc;
            affected = affectedSlides;
            isPreview = preview ?? false;
            previewSteps = steps;
          },
          onError: (error) => {
            updateLastAssistant(`Error: ${error}`);
          },
        },
      );

      // Preview response — show proposed changes, don't rebuild
      if (isPreview && previewSteps?.length) {
        setPendingPreview(previewSteps);
        // Update the message to show the preview card
        const store = usePresentationStore.getState();
        const msgs = [...store.messages];
        for (let i = msgs.length - 1; i >= 0; i--) {
          if (msgs[i].role === "assistant") {
            msgs[i] = { ...msgs[i], content: description, type: "preview", steps: previewSteps };
            break;
          }
        }
        usePresentationStore.setState({ messages: msgs });
      } else if (affected.length === 0 && description) {
        // Question/feedback response
        updateLastAssistant(description);
      } else if (deckId) {
        // Actual modification applied
        const deckData = await getDeck(deckId);
        setDeck(deckData);
        incrementPreviewVersion();
        if (affected.length > 0) {
          setActiveSlideIndex(affected[0]);
          setAffectedSlides(affected);
          setTimeout(() => clearAffectedSlides(), 3000);
        }
        const affectedList = affected.map((i) => i + 1).join(", ");
        updateLastAssistant(
          `Done! ${description}${affected.length > 0 ? `\n\nUpdated slide${affected.length > 1 ? "s" : ""}: ${affectedList}` : ""}`,
        );
      }
    } catch (err: any) {
      if (err?.name === "AbortError") return;
      updateLastAssistant(
        `Something went wrong: ${err?.message ?? "Unknown error"}. Please try again.`,
      );
    } finally {
      setIsGenerating(false);
    }
  };

  // ── Apply pending preview modifications ─────────────────────────

  const handleApply = async (stepIndices: number[] | null) => {
    if (!deckId) return;

    setIsGenerating(true);
    clearPendingPreview();

    // Demote any prior preview card message to plain text so it stops rendering
    // the Apply/Cancel buttons — the render branch keys off msg.type === "preview".
    // Mirrors the pattern used in handleModify when the preview arrives.
    {
      const store = usePresentationStore.getState();
      const msgs = store.messages.map((m) =>
        m.type === "preview"
          ? { ...m, type: "text" as const, steps: undefined }
          : m,
      );
      usePresentationStore.setState({ messages: msgs });
    }

    addMessage({
      role: "assistant",
      content: "Applying changes...",
      type: "modification_progress",
    });

    try {
      let description = "";
      let affected: number[] = [];

      await applyModifications(deckId, stepIndices, {
        onStep: (_step, msg) => {
          updateLastAssistant(msg, "modification_progress");
        },
        onDone: (_id, desc, affectedSlides) => {
          description = desc;
          affected = affectedSlides;
        },
        onError: (error) => {
          updateLastAssistant(`Error: ${error}`);
        },
      });

      if (deckId) {
        const deckData = await getDeck(deckId);
        setDeck(deckData);
        incrementPreviewVersion();
        if (affected.length > 0) {
          setActiveSlideIndex(affected[0]);
          setAffectedSlides(affected);
          setTimeout(() => clearAffectedSlides(), 3000);
        }
        const affectedList = affected.map((i) => i + 1).join(", ");
        updateLastAssistant(
          `Done! ${description}${affected.length > 0 ? `\n\nUpdated slide${affected.length > 1 ? "s" : ""}: ${affectedList}` : ""}`,
        );
      }
    } catch (err: any) {
      if (err?.name === "AbortError") return;
      updateLastAssistant(`Something went wrong: ${err?.message ?? "Unknown error"}`);
    } finally {
      setIsGenerating(false);
    }
  };

  // ── Handle send ────────────────────────────────────────────────

  const handleSend = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isGenerating) return;

    addMessage({ role: "user", content: trimmed, type: "text" });
    setInput("");

    const lower = trimmed.toLowerCase();

    // Check for pending preview confirmation
    if (deckId && pendingPreview) {
      if (["yes", "apply", "apply all", "do it", "go ahead", "looks good", "confirm", "ok", "sure"].some(k => lower.includes(k))) {
        handleApply(null);
        return;
      }
      const stepMatch = lower.match(/apply step (\d+)/);
      if (stepMatch) {
        handleApply([parseInt(stepMatch[1]) - 1]);
        return;
      }
      if (["no", "cancel", "never mind", "skip", "don't", "nah"].some(k => lower.includes(k))) {
        clearPendingPreview();
        addMessage({ role: "assistant", content: "Changes cancelled. What would you like to do instead?", type: "text" });
        return;
      }
      // Not a confirmation — clear stale preview, process as new request
      clearPendingPreview();
    }

    // "show templates" command
    if (
      lower.includes("show template") ||
      lower.includes("list template") ||
      lower.includes("browse template")
    ) {
      if (templates.length > 0) {
        addMessage({
          role: "assistant",
          content: "Here are your templates:",
          type: "text",
        });
        addMessage({
          role: "assistant",
          content: "",
          type: "template_picker",
          data: templates,
        });
      } else {
        addMessage({
          role: "assistant",
          content:
            'No templates yet. Click **Templates** in the header to upload one.',
          type: "text",
        });
      }
      return;
    }

    // No template selected → prompt to select
    if (!selectedTemplateId) {
      if (templates.length > 0) {
        addMessage({
          role: "assistant",
          content:
            "First, let's pick a template. Click one below, or click **Templates** in the header to browse with details:",
          type: "text",
        });
        addMessage({
          role: "assistant",
          content: "",
          type: "template_picker",
          data: templates,
        });
      } else {
        addMessage({
          role: "assistant",
          content:
            'No templates registered. Click **Templates** in the header to upload a .pptx file first.',
          type: "text",
        });
      }
      return;
    }

    // Template selected, no deck yet → treat as content, generate
    if (!deckId) {
      handleGenerate(trimmed);
      return;
    }

    // Deck exists → modify via LLM
    handleModify(trimmed);
  };

  // ── Render messages ────────────────────────────────────────────

  const renderMessage = (msg: PresentationMessage) => {
    if (msg.type === "template_picker") {
      return (
        <div key={msg.id} className="px-4 py-2">
          <TemplatePicker
            templates={msg.data ?? templates}
            onSelect={handleSelectTemplate}
            selectedId={selectedTemplateId}
          />
        </div>
      );
    }

    // Preview card with apply/cancel buttons
    if (msg.type === "preview" && msg.steps?.length) {
      return (
        <div key={msg.id} className="px-4 py-2">
          <div className="rounded-lg border border-blue-200 bg-blue-50 p-4 max-w-[90%]">
            <p className="text-sm font-medium text-blue-900 mb-3">
              Proposed Changes:
            </p>
            {msg.steps.map((step) => (
              <div key={step.step_index} className="mb-3 last:mb-0">
                <p className="text-sm font-semibold text-blue-800">
                  Step {step.step_index + 1}: {step.label}
                </p>
                <pre className="mt-1 text-xs text-blue-700 whitespace-pre-wrap pl-4 font-sans">
                  {step.detail}
                </pre>
              </div>
            ))}
            <div className="mt-4 flex gap-2">
              <button
                onClick={() => handleApply(null)}
                disabled={isGenerating}
                className="rounded-md bg-blue-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-blue-700 transition-colors disabled:opacity-50"
              >
                Apply All
              </button>
              {msg.steps.length > 1 && msg.steps.map((step) => (
                <button
                  key={step.step_index}
                  onClick={() => handleApply([step.step_index])}
                  disabled={isGenerating}
                  className="rounded-md border border-blue-300 px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-100 transition-colors disabled:opacity-50"
                >
                  Step {step.step_index + 1} only
                </button>
              ))}
              <button
                onClick={() => {
                  clearPendingPreview();
                  addMessage({ role: "assistant", content: "Changes cancelled.", type: "text" });
                }}
                disabled={isGenerating}
                className="rounded-md border border-gray-300 px-3 py-1.5 text-xs text-gray-600 hover:bg-gray-100 transition-colors disabled:opacity-50"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      );
    }

    const isUser = msg.role === "user";

    return (
      <div
        key={msg.id}
        className={`flex px-4 py-2 ${isUser ? "justify-end" : "justify-start"}`}
      >
        <div
          className={`max-w-[85%] rounded-lg px-3 py-2 text-sm leading-relaxed ${
            isUser
              ? "bg-blue-600 text-white"
              : "bg-white text-gray-800 shadow-sm border border-gray-100"
          }`}
        >
          {(msg.type === "generation_progress" || msg.type === "modification_progress") && (
            <div className="mb-1 flex items-center gap-2">
              <div className="h-3 w-3 animate-spin rounded-full border-2 border-blue-400 border-t-transparent" />
              <span className="text-xs font-medium text-blue-600">
                Working...
              </span>
            </div>
          )}
          <div className="whitespace-pre-wrap">
            {renderFormattedText(msg.content)}
          </div>
        </div>
      </div>
    );
  };

  // ── Selected template indicator ────────────────────────────────

  const selectedTemplateName =
    templateDetail?.template_name ??
    templates.find(
      (t) => t.template_id === selectedTemplateId,
    )?.name;

  return (
    <div className="flex h-full flex-col">
      {/* Header */}
      <div className="flex items-center justify-between border-b bg-white px-4 py-2">
        <div className="flex items-center gap-3">
          <h1 className="text-sm font-semibold text-gray-700">
            Presentations
          </h1>
          <button
            onClick={onOpenTemplateManager}
            className="flex items-center gap-1.5 rounded-md border border-gray-200 px-2.5 py-1 text-xs text-gray-600 hover:bg-gray-50 hover:text-gray-800 transition-colors"
          >
            <svg
              className="h-3.5 w-3.5"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M4 6h16M4 12h16M4 18h7"
              />
            </svg>
            Templates
          </button>
          {selectedTemplateName && (
            <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-medium text-blue-700">
              {selectedTemplateName}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {(messages.length > 1 || deckId) && (
            <button
              onClick={clearChat}
              className="flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs text-gray-500 hover:bg-gray-100 hover:text-gray-700 transition-colors"
            >
              <svg
                className="h-3.5 w-3.5"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M12 4v16m8-8H4"
                />
              </svg>
              New
            </button>
          )}
          {deck && (
            <button
              onClick={openCanvas}
              className="flex items-center gap-1.5 rounded-md bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100 transition-colors"
            >
              <svg
                className="h-3.5 w-3.5"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M4 5a1 1 0 011-1h14a1 1 0 011 1v2a1 1 0 01-1 1H5a1 1 0 01-1-1V5zM4 13a1 1 0 011-1h6a1 1 0 011 1v6a1 1 0 01-1 1H5a1 1 0 01-1-1v-6zM16 13a1 1 0 011-1h2a1 1 0 011 1v6a1 1 0 01-1 1h-2a1 1 0 01-1-1v-6z"
                />
              </svg>
              Slides
            </button>
          )}
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto py-4">
        {messages.length === 0 && (
          <div className="flex h-full items-center justify-center">
            <div className="text-center text-gray-400">
              <svg
                className="mx-auto mb-3 h-12 w-12"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={1.5}
                  d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z"
                />
              </svg>
              <p className="text-sm">Starting up...</p>
            </div>
          </div>
        )}
        {messages.map(renderMessage)}
        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <form onSubmit={handleSend} className="border-t bg-white px-4 py-3">
        <div className="flex items-end gap-2">
          <div className="relative flex-1">
            {/* Drag handle — top right corner, diagonal lines */}
            <div
              className="absolute right-1 top-1 z-10 cursor-ns-resize select-none rounded p-1 text-gray-400 hover:text-gray-600"
              title="Drag to resize"
              onMouseDown={(e) => {
                e.preventDefault();
                dragRef.current = { startY: e.clientY, startH: textareaHeight };
                const onMove = (ev: MouseEvent) => {
                  if (!dragRef.current) return;
                  // Dragging UP = larger (negative delta = more height)
                  const delta = dragRef.current.startY - ev.clientY;
                  const newH = Math.max(72, Math.min(window.innerHeight * 0.6, dragRef.current.startH + delta));
                  setTextareaHeight(newH);
                };
                const onUp = () => {
                  dragRef.current = null;
                  document.removeEventListener("mousemove", onMove);
                  document.removeEventListener("mouseup", onUp);
                };
                document.addEventListener("mousemove", onMove);
                document.addEventListener("mouseup", onUp);
              }}
            >
              <svg className="h-3 w-3" viewBox="0 0 10 10" stroke="currentColor" strokeWidth="1.2" fill="none">
                <line x1="3" y1="0" x2="10" y2="7" />
                <line x1="6" y1="0" x2="10" y2="4" />
                <line x1="9" y1="0" x2="10" y2="1" />
              </svg>
            </div>
            <textarea
              ref={textareaRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend(e);
                }
              }}
              placeholder={
                isGenerating
                  ? "Generating..."
                  : !selectedTemplateId
                    ? "Pick a template first, or type your request..."
                    : !deckId
                      ? "Paste your content here — project info, scope, deliverables..."
                      : "Describe changes to make..."
              }
              style={{ height: `${textareaHeight}px` }}
              className="w-full resize-none rounded-lg border border-gray-300 px-3 py-2 pr-6 text-sm placeholder-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              disabled={isGenerating}
            />
          </div>
          <button
            type="submit"
            disabled={isGenerating || !input.trim()}
            aria-label="Send"
            className="inline-flex items-center justify-center rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <svg
              className="h-4 w-4"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8"
              />
            </svg>
          </button>
        </div>
      </form>
    </div>
  );
}

/** Renders text with **bold** markers as <strong> elements. */
function renderFormattedText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={i} className="font-semibold">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return part;
  });
}
