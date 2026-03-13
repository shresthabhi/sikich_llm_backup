import { useState, useEffect } from "react";
import RedactNamesList from "./RedactNamesList";
import DoNotRedactList from "./DoNotRedactList";
import CandidateExtractor from "./CandidateExtractor";
import CleanupPanel from "./CleanupPanel";
import { getAnonymizationStatus } from "@/api/anonymization";

type Tab = "redact" | "dnr" | "extract" | "actions";

export default function AnonymizationPage() {
  const [tab, setTab] = useState<Tab>("redact");
  const [pendingCount, setPendingCount] = useState(0);

  useEffect(() => {
    getAnonymizationStatus()
      .then((s) => setPendingCount(s.pending_count))
      .catch(() => {});
  }, [tab]);

  const tabs: { id: Tab; label: string; badge?: number }[] = [
    { id: "redact", label: "Redact Names", badge: pendingCount || undefined },
    { id: "dnr", label: "Do Not Redact" },
    { id: "extract", label: "Extract Names" },
    { id: "actions", label: "Actions" },
  ];

  return (
    <div className="mx-auto max-w-5xl px-4 py-6 sm:px-6">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Anonymization</h1>
        <p className="mt-1 text-sm text-gray-500">
          Manage names for document anonymization. Extract candidates from files,
          review and approve, then create anonymized versions.
        </p>
      </div>

      {/* Tab bar */}
      <div className="mb-6 flex gap-1 border-b">
        {tabs.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`relative px-4 py-2.5 text-sm font-medium transition-colors ${
              tab === t.id
                ? "border-b-2 border-blue-600 text-blue-600"
                : "text-gray-500 hover:text-gray-700"
            }`}
          >
            {t.label}
            {t.badge != null && t.badge > 0 && (
              <span className="ml-1.5 inline-flex h-5 min-w-[20px] items-center justify-center rounded-full bg-amber-100 px-1.5 text-xs font-medium text-amber-700">
                {t.badge}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {tab === "redact" && <RedactNamesList />}
      {tab === "dnr" && <DoNotRedactList />}
      {tab === "extract" && <CandidateExtractor />}
      {tab === "actions" && <CleanupPanel />}
    </div>
  );
}
