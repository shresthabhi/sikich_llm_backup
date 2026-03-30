import { useEffect, useState } from "react";
import {
  listRedactNames,
  deleteRedactName,
  addDnrName,
} from "@/api/anonymization";
import type { RedactName } from "@/types/anonymization";

const LABEL_COLORS: Record<string, string> = {
  ORG: "bg-purple-100 text-purple-700",
  PERSON: "bg-blue-100 text-blue-700",
  EMAIL: "bg-teal-100 text-teal-700",
  PHONE: "bg-orange-100 text-orange-700",
  DATE: "bg-pink-100 text-pink-700",
  ADDRESS: "bg-indigo-100 text-indigo-700",
  MONEY: "bg-green-100 text-green-700",
  PERCENTAGE: "bg-yellow-100 text-yellow-700",
};

const LABEL_ORDER = ["ORG", "PERSON", "EMAIL", "PHONE", "DATE", "ADDRESS", "MONEY", "PERCENTAGE", "OTHER"];

export default function ApprovedNamesList() {
  const [names, setNames] = useState<RedactName[]>([]);
  const [loading, setLoading] = useState(true);
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(new Set());

  const load = async () => {
    setLoading(true);
    try {
      const data = await listRedactNames("approved");
      setNames(data);
    } catch {
      /* ignore */
    }
    setLoading(false);
  };

  useEffect(() => {
    load();
  }, []);

  const handleDelete = async (name: string) => {
    await deleteRedactName(name);
    load();
  };

  const handleMoveToDnr = async (name: string) => {
    await addDnrName(name, "Moved from approved list");
    load();
  };

  const toggleGroupCollapse = (label: string) => {
    setCollapsedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(label)) next.delete(label);
      else next.add(label);
      return next;
    });
  };

  // Group by entity label
  const grouped = names.reduce<Record<string, RedactName[]>>((acc, n) => {
    const label = n.entity_label || "OTHER";
    if (!acc[label]) acc[label] = [];
    acc[label].push(n);
    return acc;
  }, {});
  const sortedLabels = Object.keys(grouped).sort(
    (a, b) =>
      (LABEL_ORDER.indexOf(a) === -1 ? 99 : LABEL_ORDER.indexOf(a)) -
      (LABEL_ORDER.indexOf(b) === -1 ? 99 : LABEL_ORDER.indexOf(b)),
  );

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-500">
        These names will be redacted when anonymization runs. Remove or move to DNR if needed.
      </p>

      {loading ? (
        <p className="text-sm text-gray-500">Loading...</p>
      ) : names.length === 0 ? (
        <p className="text-sm text-gray-400">
          No approved names yet. Approve names from the Redact Names tab.
        </p>
      ) : (
        <div className="space-y-3">
          {sortedLabels.map((label) => {
            const items = grouped[label];
            const badgeColor = LABEL_COLORS[label] ?? "bg-gray-100 text-gray-600";
            const isCollapsed = collapsedGroups.has(label);

            return (
              <div key={label}>
                <button
                  onClick={() => toggleGroupCollapse(label)}
                  className="mb-1 flex items-center gap-1.5 text-left"
                >
                  <span className="text-xs text-gray-400">
                    {isCollapsed ? "\u25B6" : "\u25BC"}
                  </span>
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${badgeColor}`}>
                    {label}
                  </span>
                  <span className="text-xs text-gray-400">({items.length})</span>
                </button>
                {!isCollapsed && (
                  <div className="divide-y rounded-lg border">
                    {items.map((n) => (
                      <div
                        key={n.name}
                        className="flex items-center gap-3 px-4 py-2.5 text-sm"
                      >
                        <span className="flex-1 font-medium">{n.name}</span>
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
                          Remove
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
