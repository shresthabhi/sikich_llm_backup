import { useEffect, useState } from "react";
import {
  listRedactNames,
  addRedactName,
  approveRedactNames,
  deleteRedactName,
  addDnrName,
} from "@/api/anonymization";
import type { RedactName } from "@/types/anonymization";

export default function RedactNamesList() {
  const [names, setNames] = useState<RedactName[]>([]);
  const [loading, setLoading] = useState(true);
  const [newName, setNewName] = useState("");
  const [filter, setFilter] = useState<"all" | "pending" | "approved">("all");
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const load = async () => {
    setLoading(true);
    try {
      const data = await listRedactNames(filter === "all" ? undefined : filter);
      setNames(data);
    } catch {
      /* ignore */
    }
    setLoading(false);
  };

  useEffect(() => {
    load();
  }, [filter]);

  const handleAdd = async () => {
    const trimmed = newName.trim();
    if (!trimmed) return;
    await addRedactName(trimmed, { status: "approved", source_type: "manual" });
    setNewName("");
    load();
  };

  const handleApprove = async () => {
    if (selected.size === 0) return;
    await approveRedactNames([...selected]);
    setSelected(new Set());
    load();
  };

  const handleDelete = async (name: string) => {
    await deleteRedactName(name);
    selected.delete(name);
    setSelected(new Set(selected));
    load();
  };

  const handleMoveToDnr = async (name: string) => {
    await addDnrName(name, "Moved from redact list");
    load();
  };

  const toggleSelect = (name: string) => {
    const next = new Set(selected);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    setSelected(next);
  };

  const pendingCount = names.filter((n) => n.status === "pending").length;

  return (
    <div className="space-y-4">
      {/* Add name */}
      <div className="flex gap-2">
        <input
          className="flex-1 rounded-lg border px-3 py-2 text-sm"
          placeholder="Add a name to redact..."
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleAdd()}
        />
        <button
          onClick={handleAdd}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
        >
          Add
        </button>
      </div>

      {/* Filter + bulk actions */}
      <div className="flex items-center justify-between">
        <div className="flex gap-1">
          {(["all", "pending", "approved"] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                filter === f
                  ? "bg-blue-100 text-blue-700"
                  : "text-gray-500 hover:bg-gray-100"
              }`}
            >
              {f.charAt(0).toUpperCase() + f.slice(1)}
              {f === "pending" && pendingCount > 0 && (
                <span className="ml-1 rounded-full bg-amber-100 px-1.5 text-amber-700">
                  {pendingCount}
                </span>
              )}
            </button>
          ))}
        </div>

        {selected.size > 0 && (
          <button
            onClick={handleApprove}
            className="rounded-lg bg-green-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-green-700"
          >
            Approve Selected ({selected.size})
          </button>
        )}
      </div>

      {/* Name list */}
      {loading ? (
        <p className="text-sm text-gray-500">Loading...</p>
      ) : names.length === 0 ? (
        <p className="text-sm text-gray-500">No names found.</p>
      ) : (
        <div className="divide-y rounded-lg border">
          {names.map((n) => (
            <div
              key={n.name}
              className="flex items-center gap-3 px-4 py-2.5 text-sm"
            >
              {n.status === "pending" && (
                <input
                  type="checkbox"
                  checked={selected.has(n.name)}
                  onChange={() => toggleSelect(n.name)}
                  className="h-4 w-4 rounded border-gray-300"
                />
              )}
              <span className="flex-1 font-medium">{n.name}</span>
              <span
                className={`rounded-full px-2 py-0.5 text-xs ${
                  n.status === "approved"
                    ? "bg-green-100 text-green-700"
                    : "bg-amber-100 text-amber-700"
                }`}
              >
                {n.status}
              </span>
              <span className="text-xs text-gray-400">{n.source_type}</span>
              <button
                onClick={() => handleMoveToDnr(n.name)}
                className="text-xs text-gray-400 hover:text-blue-600"
                title="Move to Do Not Redact"
              >
                DNR
              </button>
              <button
                onClick={() => handleDelete(n.name)}
                className="text-xs text-gray-400 hover:text-red-600"
              >
                Delete
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
