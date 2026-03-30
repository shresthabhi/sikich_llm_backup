import { useEffect, useState } from "react";
import {
  listRedactNames,
  addRedactName,
  approveRedactNames,
  deleteRedactName,
  addDnrName,
  bulkDeleteRedactNames,
  bulkMoveToDnr,
  updateRedactNameLabel,
} from "@/api/anonymization";
import type { RedactName } from "@/types/anonymization";
import { useToast } from "@/components/ui/Toast";

const ENTITY_LABELS = ["ORG", "PERSON", "EMAIL", "PHONE", "DATE", "ADDRESS", "MONEY", "PERCENTAGE"];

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

function groupByLabel(items: RedactName[]) {
  const grouped = items.reduce<Record<string, RedactName[]>>((acc, n) => {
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
  return { grouped, sortedLabels };
}

export default function PendingApprovalList() {
  const { toast } = useToast();
  const [names, setNames] = useState<RedactName[]>([]);
  const [loading, setLoading] = useState(true);
  const [newName, setNewName] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(new Set());

  const load = async () => {
    setLoading(true);
    try {
      const data = await listRedactNames("pending");
      setNames(data);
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
    await addRedactName(trimmed, { status: "pending", source_type: "manual" });
    setNewName("");
    load();
  };

  const handleApprove = async () => {
    if (selected.size === 0) return;
    const count = selected.size;
    await approveRedactNames([...selected]);
    setSelected(new Set());
    load();
    toast("success", `${count} name(s) approved`);
  };

  const handleDelete = async (name: string) => {
    const scrollPos = window.scrollY;
    await deleteRedactName(name);
    selected.delete(name);
    setSelected(new Set(selected));
    await load();
    requestAnimationFrame(() => window.scrollTo(0, scrollPos));
  };

  const handleMoveToDnr = async (name: string) => {
    const scrollPos = window.scrollY;
    await addDnrName(name, "Moved from redact list");
    await load();
    requestAnimationFrame(() => window.scrollTo(0, scrollPos));
  };

  const handleBulkDelete = async () => {
    if (selected.size === 0) return;
    const count = selected.size;
    const scrollPos = window.scrollY;
    await bulkDeleteRedactNames([...selected]);
    setSelected(new Set());
    await load();
    requestAnimationFrame(() => window.scrollTo(0, scrollPos));
    toast("success", `${count} name(s) deleted`);
  };

  const handleBulkDnr = async () => {
    if (selected.size === 0) return;
    const count = selected.size;
    const scrollPos = window.scrollY;
    await bulkMoveToDnr([...selected]);
    setSelected(new Set());
    await load();
    requestAnimationFrame(() => window.scrollTo(0, scrollPos));
    toast("success", `${count} name(s) moved to DNR`);
  };

  const handleLabelChange = async (name: string, newLabel: string) => {
    const scrollPos = window.scrollY;
    await updateRedactNameLabel(name, newLabel);
    await load();
    requestAnimationFrame(() => window.scrollTo(0, scrollPos));
  };

  const toggleSelect = (name: string) => {
    const next = new Set(selected);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    setSelected(next);
  };

  const toggleGroupCollapse = (label: string) => {
    setCollapsedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(label)) next.delete(label);
      else next.add(label);
      return next;
    });
  };

  const toggleGroupSelect = (groupNames: string[]) => {
    setSelected((prev) => {
      const next = new Set(prev);
      const allSelected = groupNames.every((n) => next.has(n));
      if (allSelected) {
        groupNames.forEach((n) => next.delete(n));
      } else {
        groupNames.forEach((n) => next.add(n));
      }
      return next;
    });
  };

  const { grouped, sortedLabels } = groupByLabel(names);

  return (
    <div className="space-y-4">
      {/* Add name */}
      <div className="flex gap-2">
        <input
          className="flex-1 rounded-lg border px-3 py-2 text-sm"
          placeholder="Add a name to review..."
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

      {/* Bulk actions bar */}
      {selected.size > 0 && (
        <div className="sticky top-0 z-10 flex items-center gap-2 rounded-lg bg-blue-50 px-4 py-2 shadow-sm">
          <span className="text-sm text-blue-700">
            {selected.size} name(s) selected
          </span>
          <div className="ml-auto flex gap-2">
            <button
              onClick={handleApprove}
              className="rounded-lg bg-green-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-green-700"
            >
              Approve
            </button>
            <button
              onClick={handleBulkDnr}
              className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
            >
              Move to DNR
            </button>
            <button
              onClick={handleBulkDelete}
              className="rounded-lg bg-red-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-700"
            >
              Delete
            </button>
          </div>
        </div>
      )}

      {/* Pending names grouped by entity type */}
      {loading ? (
        <p className="text-sm text-gray-500">Loading...</p>
      ) : names.length === 0 ? (
        <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center">
          <p className="text-sm text-gray-400">No pending names to review.</p>
          <p className="mt-1 text-xs text-gray-400">
            Go to the <strong>Extract Names</strong> tab to discover entities from your documents.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {sortedLabels.map((label) => {
            const items = grouped[label];
            const badgeColor = LABEL_COLORS[label] ?? "bg-gray-100 text-gray-600";
            const isCollapsed = collapsedGroups.has(label);
            const groupNames = items.map((n) => n.name);
            const allSelected = groupNames.every((n) => selected.has(n));
            const someSelected = groupNames.some((n) => selected.has(n));

            return (
              <div key={label}>
                <div className="mb-1 flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={allSelected}
                    ref={(el) => {
                      if (el) el.indeterminate = someSelected && !allSelected;
                    }}
                    onChange={() => toggleGroupSelect(groupNames)}
                    className="h-4 w-4 rounded border-gray-300"
                    title={`Select all ${label}`}
                  />
                  <button
                    onClick={() => toggleGroupCollapse(label)}
                    className="flex items-center gap-1.5 text-left"
                  >
                    <span className="text-xs text-gray-400">
                      {isCollapsed ? "\u25B6" : "\u25BC"}
                    </span>
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${badgeColor}`}>
                      {label}
                    </span>
                    <span className="text-xs text-gray-400">({items.length})</span>
                  </button>
                </div>
                {!isCollapsed && (
                  <div className="divide-y rounded-lg border">
                    {items.map((n) => (
                      <div
                        key={n.name}
                        className="flex items-center gap-3 px-4 py-2.5 text-sm"
                      >
                        <input
                          type="checkbox"
                          checked={selected.has(n.name)}
                          onChange={() => toggleSelect(n.name)}
                          className="h-4 w-4 rounded border-gray-300"
                        />
                        <span className="flex-1 font-medium">{n.name}</span>
                        <select
                          value={n.entity_label}
                          onChange={(e) => handleLabelChange(n.name, e.target.value)}
                          className="rounded border border-gray-200 px-1.5 py-0.5 text-xs text-gray-600"
                          title="Change entity type"
                        >
                          {ENTITY_LABELS.map((l) => (
                            <option key={l} value={l}>{l}</option>
                          ))}
                        </select>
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
          })}
        </div>
      )}
    </div>
  );
}
