import { useState, type KeyboardEvent } from "react";
import Badge from "@/components/ui/Badge";

interface TagEditorProps {
  tags: string[];
  onChange: (tags: string[]) => void;
  readonly?: boolean;
}

export default function TagEditor({ tags, onChange, readonly }: TagEditorProps) {
  const [input, setInput] = useState("");

  const addTag = (tag: string) => {
    const trimmed = tag.trim().toLowerCase();
    if (trimmed && !tags.includes(trimmed)) {
      onChange([...tags, trimmed]);
    }
    setInput("");
  };

  const removeTag = (tag: string) => {
    onChange(tags.filter((t) => t !== tag));
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      addTag(input);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {tags.map((t) => (
        <Badge key={t} onRemove={readonly ? undefined : () => removeTag(t)}>
          {t}
        </Badge>
      ))}
      {!readonly && (
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          onBlur={() => input && addTag(input)}
          placeholder="Add tag..."
          className="w-20 border-none bg-transparent px-1 py-0.5 text-xs outline-none
            placeholder-gray-400 focus:ring-0"
        />
      )}
    </div>
  );
}
