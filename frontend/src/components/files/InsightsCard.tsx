interface InsightsCardProps {
  insights: Record<string, unknown> | null;
}

export default function InsightsCard({ insights }: InsightsCardProps) {
  if (!insights) {
    return (
      <div className="rounded-lg border bg-white p-4 text-sm text-gray-500 animate-pulse">
        Loading insights...
      </div>
    );
  }

  const total = (insights.total_documents as number) ?? 0;
  const unclassified = (insights.unclassified as string[]) ?? [];
  const missingSummaries = (insights.missing_summaries as string[]) ?? [];
  const techCounts = (insights.technology_counts as Record<string, number>) ?? {};
  const clientCounts = (insights.client_doc_counts as Record<string, number>) ?? {};

  const topTechs = Object.entries(techCounts)
    .sort(([, a], [, b]) => b - a)
    .slice(0, 5);

  const topClients = Object.entries(clientCounts)
    .sort(([, a], [, b]) => b - a)
    .slice(0, 5);

  return (
    <div className="rounded-lg border bg-white p-4 space-y-3">
      <h3 className="text-sm font-semibold text-gray-800">Collection Insights</h3>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Total Documents" value={total} />
        <Stat label="Unclassified" value={unclassified.length} warn={unclassified.length > 0} />
        <Stat label="Missing Summaries" value={missingSummaries.length} warn={missingSummaries.length > 0} />
        <Stat label="Clients" value={Object.keys(clientCounts).length} />
      </div>

      {topTechs.length > 0 && (
        <div>
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">Top Technologies</p>
          <div className="flex flex-wrap gap-1.5">
            {topTechs.map(([tech, count]) => (
              <span key={tech} className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-700 border border-amber-200">
                {tech} <span className="text-amber-500">({count})</span>
              </span>
            ))}
          </div>
        </div>
      )}

      {topClients.length > 0 && (
        <div>
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">Top Clients</p>
          <div className="flex flex-wrap gap-1.5">
            {topClients.map(([client, count]) => (
              <span key={client} className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-medium text-blue-700 border border-blue-200">
                {client} <span className="text-blue-500">({count})</span>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function Stat({ label, value, warn }: { label: string; value: number; warn?: boolean }) {
  return (
    <div className="rounded-lg bg-gray-50 p-3 text-center">
      <p className={`text-2xl font-bold ${warn ? "text-amber-600" : "text-gray-900"}`}>{value}</p>
      <p className="text-xs text-gray-500 mt-0.5">{label}</p>
    </div>
  );
}
