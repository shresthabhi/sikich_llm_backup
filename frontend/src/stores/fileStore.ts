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
  /**
   * Update one row by stable id. Falls back to `name` matching when no
   * id-keyed row matches (back-compat with older event payloads that did
   * not carry file_id).
   */
  updateUploadFile: (
    id: string,
    updater: (f: UploadFileState) => UploadFileState,
    fallbackName?: string,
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

  updateUploadFile: (id, updater, fallbackName) =>
    set((s) => {
      if (!s.uploadSession) return s;

      // Match by stable id first.
      let matched = s.uploadSession.files.some((f) => f.id === id);
      // Fall back to name when no id row exists AND the name maps to a
      // single row (avoids collapsing two same-name uploads).
      let matchByName = false;
      if (!matched && fallbackName) {
        const named = s.uploadSession.files.filter(
          (f) => f.name === fallbackName,
        );
        if (named.length === 1) matchByName = true;
      }

      return {
        uploadSession: {
          ...s.uploadSession,
          files: s.uploadSession.files.map((f) => {
            if (f.id === id) return updater(f);
            if (matchByName && f.name === fallbackName) return updater(f);
            return f;
          }),
        },
      };
    }),
}));
