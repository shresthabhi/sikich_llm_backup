import { useEffect, useState } from "react";
import { listDnrNames, addDnrName, deleteDnrName } from "@/api/anonymization";
import type { DnrName } from "@/types/anonymization";

export default function DoNotRedactList() {
  const [names, setNames] = useState<DnrName[]>([]);
  const [loading, setLoading] = useState(true);
  const [newName, setNewName] = useState("");
  const [newReason, setNewReason] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      setNames(await listDnrNames());
    } catch {
      /* ignore */
    }
    setLoading(false);
  };

  useEffect(() => {
    load();
  }, []);

  const handleAdd = async () => {
    const trimmed = newName.trim();
    if (!trimmed) return;
    await addDnrName(trimmed, newReason.trim());
    setNewName("");
    setNewReason("");
    load();
  };

  const handleDelete = async (name: string) => {
    await deleteDnrName(name);
    load();
  };

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-600">
        Names on this list will never be redacted during anonymization.
        Adding a name here automatically removes it from the redact list.
      </p>

      {/* Add name */}
      <div className="flex gap-2">
        <input
          className="flex-1 rounded-lg border px-3 py-2 text-sm"
          placeholder="Name to protect..."
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleAdd()}
        />
        <input
          className="w-48 rounded-lg border px-3 py-2 text-sm"
          placeholder="Reason (optional)"
          value={newReason}
          onChange={(e) => setNewReason(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleAdd()}
        />
        <button
          onClick={handleAdd}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
        >
          Add
        </button>
      </div>

      {/* Name list */}
      {loading ? (
        <p className="text-sm text-gray-500">Loading...</p>
      ) : names.length === 0 ? (
        <p className="text-sm text-gray-500">No protected names.</p>
      ) : (
        <div className="divide-y rounded-lg border">
          {names.map((n) => (
            <div
              key={n.name}
              className="flex items-center gap-3 px-4 py-2.5 text-sm"
            >
              <span className="flex-1 font-medium">{n.name}</span>
              {n.reason && (
                <span className="text-xs text-gray-400">{n.reason}</span>
              )}
              <button
                onClick={() => handleDelete(n.name)}
                className="text-xs text-gray-400 hover:text-red-600"
              >
                Remove
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
