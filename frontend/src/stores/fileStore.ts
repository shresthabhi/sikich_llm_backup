import { create } from "zustand";
import type { UploadSessionState, UploadFileState } from "@/types/api";

interface FileState {
  selectedHashes: Set<string>;
  uploadProgress: "idle" | "uploading" | "done" | "error";
  devMode: boolean;
  uploadSession: UploadSessionState | null;
  activeJobId: string | null;

  toggleHash: (hash: string) => void;
  selectAll: (hashes: string[]) => void;
  clearSelection: () => void;
  setUploadProgress: (v: FileState["uploadProgress"]) => void;
  toggleDevMode: () => void;
  setUploadSession: (s: UploadSessionState | null) => void;
  updateUploadFile: (
    name: string,
    updater: (f: UploadFileState) => UploadFileState,
  ) => void;
  setActiveJobId: (id: string | null) => void;
}

export const useFileStore = create<FileState>((set) => ({
  selectedHashes: new Set(),
  uploadProgress: "idle",
  devMode: false,
  uploadSession: null,
  activeJobId: null,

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

  toggleDevMode: () => set((s) => ({ devMode: !s.devMode })),

  setUploadSession: (uploadSession) => set({ uploadSession }),

  setActiveJobId: (activeJobId) => set({ activeJobId }),

  updateUploadFile: (name, updater) =>
    set((s) => {
      if (!s.uploadSession) return s;
      return {
        uploadSession: {
          ...s.uploadSession,
          files: s.uploadSession.files.map((f) =>
            f.name === name ? updater(f) : f,
          ),
        },
      };
    }),
}));
