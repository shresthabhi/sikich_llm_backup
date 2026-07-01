import { useState } from "react";

/**
 * Adaptive renderer for category-specific extracted entities.
 *
 * Each field gets its own content-sized box. Rendering is type-aware:
 * strings inline, lists as chips, action items as rows, rate maps as a
 * mini-table. Long / many-item fields collapse behind a "show all (N)"
 * toggle. Missing values render as a muted NULL so the layout stays stable
 * and the user sees exactly what the document lacked.
 */

const COLLAPSE_THRESHOLD = 5;

/** snake_case / camelCase key → "Title Case" label. */
function humanize(key: string): string {
  return key
    .replace(/_/g, " ")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function isEmpty(v: unknown): boolean {
  if (v == null) return true;
  if (typeof v === "string") return v.trim() === "";
  if (Array.isArray(v)) return v.length === 0;
  if (typeof v === "object") return Object.keys(v as object).length === 0;
  return false;
}

function NullChip() {
  return (
    <span className="inline-flex items-center rounded bg-gray-100 px-1.5 py-0.5 text-[11px] font-medium uppercase tracking-wide text-gray-400">
      null
    </span>
  );
}

/** Heuristic: is this an action-item-style list (array of task objects)? */
function isActionItemList(v: unknown): v is Array<Record<string, unknown>> {
  return (
    Array.isArray(v) &&
    v.length > 0 &&
    v.every((it) => it != null && typeof it === "object" && !Array.isArray(it))
  );
}

function ListValue({ items }: { items: unknown[] }) {
  const [expanded, setExpanded] = useState(false);
  const visible = expanded ? items : items.slice(0, COLLAPSE_THRESHOLD);
  const hidden = items.length - visible.length;

  return (
    <div className="flex flex-col gap-1">
      <div className="flex flex-wrap gap-1">
        {visible.map((it, i) => (
          <span
            key={i}
            className="inline-flex items-center rounded bg-blue-50 px-2 py-0.5 text-xs text-blue-700"
          >
            {String(it)}
          </span>
        ))}
      </div>
      {(hidden > 0 || expanded) && items.length > COLLAPSE_THRESHOLD && (
        <button
          type="button"
          onClick={() => setExpanded((e) => !e)}
          className="self-start text-[11px] font-medium text-blue-600 hover:underline"
        >
          {expanded ? "show less" : `show all (${items.length})`}
        </button>
      )}
    </div>
  );
}

function ActionItemsValue({ items }: { items: Array<Record<string, unknown>> }) {
  const [expanded, setExpanded] = useState(false);
  const visible = expanded ? items : items.slice(0, COLLAPSE_THRESHOLD);
  const hidden = items.length - visible.length;

  return (
    <div className="flex flex-col gap-1.5">
      {visible.map((it, i) => {
        const cells = Object.entries(it).filter(([, val]) => !isEmpty(val));
        return (
          <div
            key={i}
            className="rounded border border-gray-200 bg-white px-2 py-1.5 text-xs"
          >
            {cells.length > 0 ? (
              <div className="flex flex-wrap gap-x-3 gap-y-0.5">
                {cells.map(([k, val]) => (
                  <span key={k}>
                    <span className="text-gray-400">{humanize(k)}: </span>
                    <span className="text-gray-700">{String(val)}</span>
                  </span>
                ))}
              </div>
            ) : (
              <NullChip />
            )}
          </div>
        );
      })}
      {items.length > COLLAPSE_THRESHOLD && (
        <button
          type="button"
          onClick={() => setExpanded((e) => !e)}
          className="self-start text-[11px] font-medium text-blue-600 hover:underline"
        >
          {expanded ? "show less" : `show all (${items.length})`}
        </button>
      )}
    </div>
  );
}

function ObjectValue({ obj }: { obj: Record<string, unknown> }) {
  const entries = Object.entries(obj).filter(([, v]) => !isEmpty(v));
  if (entries.length === 0) return <NullChip />;
  return (
    <table className="text-xs">
      <tbody>
        {entries.map(([k, v]) => (
          <tr key={k}>
            <td className="pr-3 align-top font-medium text-gray-500">{humanize(k)}</td>
            <td className="text-gray-700">{String(v)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function FieldValue({ value }: { value: unknown }) {
  if (isEmpty(value)) return <NullChip />;

  if (Array.isArray(value)) {
    if (isActionItemList(value)) {
      return <ActionItemsValue items={value as Array<Record<string, unknown>>} />;
    }
    return <ListValue items={value} />;
  }

  if (typeof value === "object" && value !== null) {
    return <ObjectValue obj={value as Record<string, unknown>} />;
  }

  return <span className="whitespace-pre-wrap break-words text-gray-700">{String(value)}</span>;
}

export default function EntityFields({
  entities,
}: {
  entities: Record<string, unknown> | null | undefined;
}) {
  const fields = entities ? Object.entries(entities) : [];

  if (fields.length === 0) {
    return <p className="text-xs italic text-gray-400">Not extracted</p>;
  }

  return (
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
      {fields.map(([key, value]) => (
        <div
          key={key}
          className="min-w-[140px] rounded-md border border-gray-200 bg-gray-50/50 px-2.5 py-1.5"
        >
          <div className="mb-0.5 text-[11px] font-semibold uppercase tracking-wide text-gray-500">
            {humanize(key)}
          </div>
          <div className="text-xs">
            <FieldValue value={value} />
          </div>
        </div>
      ))}
    </div>
  );
}
