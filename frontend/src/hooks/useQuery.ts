import { useMutation } from "@tanstack/react-query";
import { postQuery, postAgentQuery } from "@/api/query";
import { useChatStore } from "@/stores/chatStore";
import type { QueryRequest, QueryResult } from "@/types/api";

export function useAsk() {
  const { agentMode, addUserMessage, addAssistantMessage, setLoading, messages } =
    useChatStore();

  const mutation = useMutation<QueryResult, Error, string>({
    mutationFn: async (question: string) => {
      const chatHistory = messages
        .slice(-10)
        .map((m) => ({ role: m.role, content: m.content }));

      const req: QueryRequest = {
        question,
        chat_history: chatHistory,
      };

      return agentMode ? postAgentQuery(req) : postQuery(req);
    },
    onMutate: (question) => {
      addUserMessage(question);
      setLoading(true);
    },
    onSuccess: (data) => {
      addAssistantMessage(data.answer, data.sources);
    },
    onError: (err) => {
      addAssistantMessage(`Error: ${err.message}`);
    },
    onSettled: () => {
      setLoading(false);
    },
  });

  return mutation;
}
