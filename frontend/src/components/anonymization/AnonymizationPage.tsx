import { useState, useEffect } from "react";
import PendingApprovalList from "./PendingApprovalList";
import ApprovedNamesList from "./ApprovedNamesList";
import DoNotRedactList from "./DoNotRedactList";
import CandidateExtractor from "./CandidateExtractor";
import CleanupPanel from "./CleanupPanel";
import { getAnonymizationStatus } from "@/api/anonymization";

type Tab = "pending" | "approved" | "dnr" | "extract" | "actions";

export default function AnonymizationPage() {
  const [tab, setTab] = useState<Tab>("pending");
  const [pendingCount, setPendingCount] = useState(0);
  const [approvedCount, setApprovedCount] = useState(0);

  useEffect(() => {
    getAnonymizationStatus()
      .then((s) => {
        setPendingCount(s.pending_count);
        setApprovedCount(s.approved_count);
      })
      .catch(() => {});
  }, [tab]);

  const tabs: { id: Tab; label: string; badge?: number; badgeColor?: string }[] = [
    { id: "pending", label: "Pending Approval", badge: pendingCount || undefined },
    { id: "approved", label: "Approved", badge: approvedCount || undefined, badgeColor: "bg-green-100 text-green-700" },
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
              <span className={`ml-1.5 inline-flex h-5 min-w-[20px] items-center justify-center rounded-full px-1.5 text-xs font-medium ${t.badgeColor ?? "bg-amber-100 text-amber-700"}`}>
                {t.badge}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {tab === "pending" && <PendingApprovalList />}
      {tab === "approved" && <ApprovedNamesList />}
      {tab === "dnr" && <DoNotRedactList />}
      {tab === "extract" && <CandidateExtractor />}
      {tab === "actions" && <CleanupPanel />}
    </div>
  );
}
