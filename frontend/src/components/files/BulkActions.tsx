import { useState } from "react";
import Button from "@/components/ui/Button";
import Modal from "@/components/ui/Modal";
import { useFileStore } from "@/stores/fileStore";
import { useBulkDelete, useBulkTag } from "@/hooks/useDocuments";
import { useToast } from "@/components/ui/Toast";
import TagEditor from "./TagEditor";

export default function BulkActions() {
  const { selectedHashes, clearSelection } = useFileStore();
  const bulkDel = useBulkDelete();
  const bulkTagMut = useBulkTag();
  const [tags, setTags] = useState<string[]>([]);
  const [showTagInput, setShowTagInput] = useState(false);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const { toast } = useToast();

  const count = selectedHashes.size;
  if (count === 0) return null;

  const handleDelete = async () => {
    setShowDeleteModal(false);
    await bulkDel.mutateAsync(Array.from(selectedHashes));
    toast("success", `${count} file(s) deleted`);
    clearSelection();
  };

  const handleTag = async () => {
    if (tags.length === 0) return;
    await bulkTagMut.mutateAsync({
      hashes: Array.from(selectedHashes),
      tags,
    });
    setTags([]);
    setShowTagInput(false);
    clearSelection();
  };

  return (
    <div className="sticky top-0 z-10 flex flex-wrap items-center gap-3 rounded-lg border bg-blue-50 px-4 py-2 shadow-sm">
      <span className="text-sm font-medium text-blue-700">
        {count} selected
      </span>

      <Button variant="danger" size="sm" onClick={() => setShowDeleteModal(true)} disabled={bulkDel.isPending}>
        Delete
      </Button>

      <Modal open={showDeleteModal} onClose={() => setShowDeleteModal(false)} title="Confirm Deletion">
        <p className="text-sm text-gray-600 mb-4">
          Are you sure you want to delete <strong>{count} file(s)</strong>? This will remove them from blob storage, search index, and metadata. This cannot be undone.
        </p>
        <div className="flex justify-end gap-2">
          <button onClick={() => setShowDeleteModal(false)} className="rounded-lg px-4 py-2 text-sm text-gray-600 hover:bg-gray-100">
            Cancel
          </button>
          <button onClick={handleDelete} className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700">
            Delete {count} file(s)
          </button>
        </div>
      </Modal>

      {!showTagInput ? (
        <Button variant="secondary" size="sm" onClick={() => setShowTagInput(true)}>
          Tag
        </Button>
      ) : (
        <div className="flex items-center gap-2">
          <TagEditor tags={tags} onChange={setTags} />
          <Button size="sm" onClick={handleTag} disabled={tags.length === 0 || bulkTagMut.isPending}>
            Apply
          </Button>
          <Button variant="ghost" size="sm" onClick={() => { setShowTagInput(false); setTags([]); }}>
            Cancel
          </Button>
        </div>
      )}

      <Button variant="ghost" size="sm" onClick={clearSelection}>
        Clear
      </Button>
    </div>
  );
}
