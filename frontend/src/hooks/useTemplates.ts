import { useQuery } from "@tanstack/react-query";
import { listLegacyTemplates } from "@/api/templates";
import type { TemplatesResponse } from "@/types/api";

export function useTemplates() {
  return useQuery<TemplatesResponse>({
    queryKey: ["legacy-templates"],
    queryFn: listLegacyTemplates,
    staleTime: 60_000,
  });
}
