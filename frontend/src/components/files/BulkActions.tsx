import { useState } from "react";
import Button from "@/components/ui/Button";
import { useFileStore } from "@/stores/fileStore";
import { useBulkDelete, useBulkTag } from "@/hooks/useDocuments";
import TagEditor from "./TagEditor";

export default function BulkActions() {
  const { selectedHashes, clearSelection } = useFileStore();
  const bulkDel = useBulkDelete();
  const bulkTagMut = useBulkTag();
  const [tags, setTags] = useState<string[]>([]);
  const [showTagInput, setShowTagInput] = useState(false);

  const count = selectedHashes.size;
  if (count === 0) return null;

  const handleDelete = async () => {
    if (!confirm(`Delete ${count} file(s)?`)) return;
    await bulkDel.mutateAsync(Array.from(selectedHashes));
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
    <div className="flex flex-wrap items-center gap-3 rounded-lg border bg-blue-50 px-4 py-2">
      <span className="text-sm font-medium text-blue-700">
        {count} selected
      </span>

      <Button variant="danger" size="sm" onClick={handleDelete} disabled={bulkDel.isPending}>
        Delete
      </Button>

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
