import { useState, useEffect, useRef, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Spinner } from "@/components/ui/Badge";
import { useToast } from "@/components/ui/Toast";
import VariableStatusPanel from "./VariableStatusPanel";
import TemplatePreview from "./TemplatePreview";
import {
  getTemplateDetail,
  interpretMessage,
  generateFromTemplate,
} from "@/api/templates";
import type { TemplateDetail } from "@/types/api";

interface ChatMsg {
  role: "user" | "assistant";
  content: string;
  newlyFilled?: string[];
}

type LeftTab = "chat" | "preview";

export default function TemplateGeneratePage() {
  const { templateId } = useParams<{ templateId: string }>();
  const navigate = useNavigate();
  const { toast } = useToast();

  const [template, setTemplate] = useState<TemplateDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [variables, setVariables] = useState<Record<string, unknown>>({});
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [leftTab, setLeftTab] = useState<LeftTab>("chat");
  const [activeVarId, setActiveVarId] = useState<string | null>(null);
  const [sidebarWidth, setSidebarWidth] = useState(320);
  const isDragging = useRef(false);

  const chatEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Sidebar resize drag handler
  useEffect(() => {
    const onMouseMove = (e: MouseEvent) => {
      if (!isDragging.current) return;
      const newWidth = window.innerWidth - e.clientX;
      setSidebarWidth(Math.max(260, Math.min(600, newWidth)));
    };
    const onMouseUp = () => {
      isDragging.current = false;
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
    };
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, []);

  // Load template detail
  useEffect(() => {
    if (!templateId) return;
    setLoading(true);
    getTemplateDetail(templateId)
      .then((tpl) => {
        setTemplate(tpl);
        const defaults: Record<string, unknown> = {};
        for (const v of tpl.variables_schema) {
          if (v.default_value) defaults[v.variable_id] = v.default_value;
        }
        setVariables(defaults);

        const requiredVars = tpl.variables_schema
          .filter((v) => v.required)
          .map((v) => v.display_name);
        const greeting =
          `Welcome! Let's fill out the "${tpl.name}" template. ` +
          (requiredVars.length > 0
            ? `I need the following information:\n\n${requiredVars.map((n) => `- ${n}`).join("\n")}\n\nYou can tell me everything at once or one at a time.`
            : "This template has no required fields. You can provide any details you'd like to fill in.");

        setMessages([{ role: "assistant", content: greeting }]);
      })
      .catch((err) => {
        toast("error", err instanceof Error ? err.message : "Failed to load template");
        navigate("/templates");
      })
      .finally(() => setLoading(false));
  }, [templateId]);

  // Auto-scroll chat
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Send message
  const handleSend = useCallback(async () => {
    const msg = input.trim();
    if (!msg || !templateId || sending) return;

    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: msg }]);
    setSending(true);

    try {
      const chatHistory = messages.map((m) => ({
        role: m.role,
        content: m.content,
      }));

      const result = await interpretMessage(
        templateId,
        msg,
        variables,
        chatHistory,
      );

      // Merge: keep sidebar-filled values, overlay LLM-extracted values
      setVariables((prev) => {
        const merged = { ...prev };
        for (const [k, v] of Object.entries(result.updated_variables)) {
          if (v !== undefined && v !== null && v !== "") {
            merged[k] = v;
          }
        }
        return merged;
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: result.response,
          newlyFilled: result.newly_filled,
        },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Sorry, I had trouble processing that. Could you try again?",
        },
      ]);
    } finally {
      setSending(false);
      inputRef.current?.focus();
    }
  }, [input, templateId, sending, variables, messages]);

  const handleValueChange = (varId: string, value: string) => {
    setVariables((prev) => ({ ...prev, [varId]: value || undefined }));
  };

  const handleGenerate = async (allowPartial = false) => {
    if (!templateId) return;
    setGenerating(true);
    try {
      const result = await generateFromTemplate(templateId, variables, allowPartial);
      if (result.success && result.blob_url) {
        toast("success", `Document generated: ${result.filename}`);
        window.open(result.blob_url, "_blank");
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            content: `Document "${result.filename}" has been generated successfully! The download should start automatically.${
              result.unfilled_variables.length > 0
                ? ` Note: ${result.unfilled_variables.length} variable(s) were left unfilled.`
                : ""
            }`,
          },
        ]);
      } else {
        toast("error", result.error || "Generation failed");
      }
    } catch (err) {
      toast("error", err instanceof Error ? err.message : "Generation failed");
    } finally {
      setGenerating(false);
    }
  };

  // When a variable is clicked in sidebar, switch to preview tab
  const handleVariableClick = (varId: string) => {
    setActiveVarId(varId);
    setLeftTab("preview");
  };

  if (loading) {
    return (
      <div className="flex h-[calc(100vh-3.5rem)] items-center justify-center">
        <Spinner />
      </div>
    );
  }

  if (!template) {
    return (
      <div className="flex h-[calc(100vh-3.5rem)] items-center justify-center text-gray-500">
        Template not found
      </div>
    );
  }

  return (
    <div className="flex h-[calc(100vh-3.5rem)]">
      {/* Left panel: Tabs (Chat | Preview) */}
      <div className="flex flex-1 flex-col">
        {/* Header with tabs */}
        <div className="border-b bg-white px-6 py-3 flex items-center gap-3">
          <button
            className="rounded-lg p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
            onClick={() => navigate("/templates")}
            title="Back to templates"
          >
            <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
            </svg>
          </button>
          <div className="flex-1">
            <h2 className="text-sm font-semibold text-gray-900">{template.name}</h2>
          </div>
          {/* Tab buttons */}
          <div className="flex rounded-lg border border-gray-200 bg-gray-100 p-0.5">
            <button
              className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                leftTab === "chat"
                  ? "bg-white text-gray-900 shadow-sm"
                  : "text-gray-500 hover:text-gray-700"
              }`}
              onClick={() => setLeftTab("chat")}
            >
              Chat
            </button>
            <button
              className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                leftTab === "preview"
                  ? "bg-white text-gray-900 shadow-sm"
                  : "text-gray-500 hover:text-gray-700"
              }`}
              onClick={() => setLeftTab("preview")}
            >
              Preview
            </button>
          </div>
        </div>

        {/* Tab content */}
        {leftTab === "chat" ? (
          <>
            {/* Messages */}
            <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
              {messages.map((msg, i) => (
                <div
                  key={i}
                  className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-sm ${
                      msg.role === "user"
                        ? "bg-blue-600 text-white"
                        : "bg-white border border-gray-200 text-gray-800"
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{msg.content}</p>
                    {msg.newlyFilled && msg.newlyFilled.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {msg.newlyFilled.map((vid) => {
                          const v = template.variables_schema.find(
                            (x) => x.variable_id === vid,
                          );
                          return (
                            <span
                              key={vid}
                              className="inline-flex items-center rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-700"
                            >
                              {v?.display_name ?? vid}
                            </span>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {sending && (
                <div className="flex justify-start">
                  <div className="rounded-2xl border border-gray-200 bg-white px-4 py-2.5">
                    <Spinner className="h-4 w-4" />
                  </div>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            {/* Chat input */}
            <div className="border-t bg-white px-6 py-3">
              <div className="flex items-end gap-2">
                <textarea
                  ref={inputRef}
                  className="flex-1 resize-none rounded-lg border border-gray-300 px-4 py-2 text-sm placeholder-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
                  placeholder="Type your information here... (Shift+Enter for new line)"
                  value={input}
                  onChange={(e) => {
                    setInput(e.target.value);
                    // Auto-expand height
                    e.target.style.height = "auto";
                    e.target.style.height = Math.min(e.target.scrollHeight, 200) + "px";
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      handleSend();
                    }
                  }}
                  disabled={sending}
                  rows={1}
                  style={{ minHeight: "40px", maxHeight: "200px" }}
                />
                <button
                  className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
                  onClick={handleSend}
                  disabled={!input.trim() || sending}
                >
                  Send
                </button>
              </div>
            </div>
          </>
        ) : (
          /* Preview tab */
          <div className="flex-1 overflow-hidden">
            <TemplatePreview
              templateId={templateId!}
              activeVariableId={activeVarId}
              currentValues={variables}
              onPlaceholderClick={handleVariableClick}
            />
          </div>
        )}
      </div>

      {/* Resize handle */}
      <div
        className="w-1.5 shrink-0 cursor-col-resize bg-gray-100 hover:bg-blue-200 transition-colors flex items-center justify-center border-x border-dashed border-gray-300"
        onMouseDown={() => {
          isDragging.current = true;
          document.body.style.cursor = "col-resize";
          document.body.style.userSelect = "none";
        }}
      >
        <div className="w-0.5 h-8 bg-gray-400 rounded-full" />
      </div>

      {/* Right: Variable status panel */}
      <div className="shrink-0" style={{ width: sidebarWidth }}>
        <VariableStatusPanel
          variables={template.variables_schema}
          currentValues={variables}
          onValueChange={handleValueChange}
          onGenerate={() => handleGenerate(false)}
          onGeneratePartial={() => handleGenerate(true)}
          generating={generating}
          activeVariableId={activeVarId}
          onVariableClick={handleVariableClick}
        />
      </div>
    </div>
  );
}
