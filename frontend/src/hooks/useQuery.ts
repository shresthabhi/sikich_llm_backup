import { useMutation } from "@tanstack/react-query";
import { streamQuery } from "@/api/query";
import { useChatStore } from "@/stores/chatStore";
import type { QueryRequest } from "@/types/api";

export function useAsk() {
  const {
    agentMode,
    anonymizedMode,
    addUserMessage,
    startStreamingMessage,
    appendToken,
    finalizeStream,
    addStep,
    setLoading,
    setAbortController,
    messages,
  } = useChatStore();

  const mutation = useMutation<void, Error, string>({
    mutationFn: async (question: string) => {
      const ctrl = new AbortController();
      setAbortController(ctrl);

      const chatHistory = messages
        .slice(-10)
        .map((m) => ({ role: m.role, content: m.content }));

      const req: QueryRequest = {
        question,
        chat_history: chatHistory,
        anonymized: anonymizedMode,
      };

      const msgId = startStreamingMessage();

      try {
        await streamQuery(
          req,
          agentMode,
          (token) => appendToken(msgId, token),
          (sources) => finalizeStream(msgId, sources),
          (err) => appendToken(msgId, `\n\nError: ${err}`),
          ctrl.signal,
          (step) => addStep(msgId, step),
        );
      } catch (err) {
        // User-initiated abort — silent, no error shown
        if (err instanceof Error && err.name === "AbortError") return;
        // If streaming fails entirely, show error in the message
        appendToken(msgId, `Error: ${err instanceof Error ? err.message : String(err)}`);
      }
    },
    onMutate: (question) => {
      addUserMessage(question);
      setLoading(true);
    },
    onSettled: () => {
      setLoading(false);
      setAbortController(null);
    },
  });

  return mutation;
}
