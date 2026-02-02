import { create } from "zustand";

interface FileState {
  selectedHashes: Set<string>;
  uploadProgress: "idle" | "uploading" | "done" | "error";

  toggleHash: (hash: string) => void;
  selectAll: (hashes: string[]) => void;
  clearSelection: () => void;
  setUploadProgress: (v: FileState["uploadProgress"]) => void;
}

export const useFileStore = create<FileState>((set) => ({
  selectedHashes: new Set(),
  uploadProgress: "idle",

  toggleHash: (hash) =>
    set((s) => {
      const next = new Set(s.selectedHashes);
      if (next.has(hash)) next.delete(hash);
      else next.add(hash);
      return { selectedHashes: next };
    }),

  selectAll: (hashes) => set({ selectedHashes: new Set(hashes) }),

  clearSelection: () => set({ selectedHashes: new Set() }),

  setUploadProgress: (uploadProgress) => set({ uploadProgress }),
}));
