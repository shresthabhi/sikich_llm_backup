import { useMutation } from "@tanstack/react-query";
import { streamQuery } from "@/api/query";
import { useChatStore } from "@/stores/chatStore";
import type { QueryRequest } from "@/types/api";

export function useAsk() {
  const {
    agentMode,
    addUserMessage,
    addAssistantMessage,
    startStreamingMessage,
    appendToken,
    finalizeStream,
    setLoading,
    messages,
  } = useChatStore();

  const mutation = useMutation<void, Error, string>({
    mutationFn: async (question: string) => {
      const chatHistory = messages
        .slice(-10)
        .map((m) => ({ role: m.role, content: m.content }));

      const req: QueryRequest = {
        question,
        chat_history: chatHistory,
      };

      const msgId = startStreamingMessage();

      try {
        await streamQuery(
          req,
          agentMode,
          (token) => appendToken(msgId, token),
          (sources) => finalizeStream(msgId, sources),
          (err) => appendToken(msgId, `\n\nError: ${err}`),
        );
      } catch (err) {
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
    },
  });

  return mutation;
}
