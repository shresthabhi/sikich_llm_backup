import { useQuery } from "@tanstack/react-query";
import { listTemplates } from "@/api/templates";
import type { TemplatesResponse } from "@/types/api";

export function useTemplates() {
  return useQuery<TemplatesResponse>({
    queryKey: ["templates"],
    queryFn: listTemplates,
    staleTime: 60_000,
  });
}
