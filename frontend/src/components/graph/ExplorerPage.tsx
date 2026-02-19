import { useEffect, useState, useCallback, useRef } from "react";
import ForceGraph2D from "react-force-graph-2d";
import {
  fetchGraphOverview,
  fetchNodeDetails,
  type GraphNode,
  type GraphEdge,
  type NodeDetails,
} from "@/api/graph";

/* ── Colour & size config ────────────────────────────── */

const LABEL_COLORS: Record<string, string> = {
  Client: "#3B82F6",
  Project: "#10B981",
  Technology: "#F59E0B",
  Document: "#6B7280",
};

const LABEL_SIZES: Record<string, number> = {
  Client: 20,
  Project: 15,
  Technology: 12,
  Document: 8,
};

/* ── Types for the force graph ───────────────────────── */

interface FGNode {
  id: string;
  label: string;
  name: string;
  pk: string;
  color: string;
  val: number;
  x?: number;
  y?: number;
}

interface FGLink {
  source: string | FGNode;
  target: string | FGNode;
  label: string;
}

interface FGGraphData {
  nodes: FGNode[];
  links: FGLink[];
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type AnyFGGraphData = any;

/* ── Component ───────────────────────────────────────── */

export default function ExplorerPage() {
  const [graphData, setFGGraphData] = useState<FGGraphData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<FGNode | null>(null);
  const [nodeDetails, setNodeDetails] = useState<NodeDetails | null>(null);
  const [hoveredNode, setHoveredNode] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  /* Fetch graph data on mount */
  useEffect(() => {
    fetchGraphOverview()
      .then((data) => {
        const nodes: FGNode[] = data.nodes.map((n: GraphNode) => ({
          id: n.id,
          label: n.label,
          name: n.name,
          pk: n.pk,
          color: LABEL_COLORS[n.label] ?? "#9CA3AF",
          val: LABEL_SIZES[n.label] ?? 10,
        }));
        const links: FGLink[] = data.edges.map((e: GraphEdge) => ({
          source: e.source,
          target: e.target,
          label: e.label,
        }));
        setFGGraphData({ nodes, links });
      })
      .catch((e) => setError(e.message ?? "Failed to load graph"))
      .finally(() => setLoading(false));
  }, []);

  /* Fetch node details on click */
  const handleNodeClick = useCallback((node: FGNode) => {
    setSelectedNode(node);
    setNodeDetails(null);
    fetchNodeDetails(node.id, node.pk)
      .then(setNodeDetails)
      .catch(() => setNodeDetails(null));
  }, []);

  /* Highlight connected nodes on hover */
  const connectedIds = new Set<string>();
  if (hoveredNode && graphData) {
    for (const link of graphData.links) {
      const src = typeof link.source === "object" ? (link.source as FGNode).id : link.source;
      const tgt = typeof link.target === "object" ? (link.target as FGNode).id : link.target;
      if (src === hoveredNode) connectedIds.add(tgt);
      if (tgt === hoveredNode) connectedIds.add(src);
    }
    connectedIds.add(hoveredNode);
  }

  if (loading) {
    return (
      <div className="flex h-[calc(100vh-3.5rem)] items-center justify-center">
        <p className="text-gray-500 animate-pulse">Loading knowledge graph...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex h-[calc(100vh-3.5rem)] items-center justify-center">
        <div className="text-center space-y-2">
          <p className="text-red-600 font-medium">Failed to load graph</p>
          <p className="text-sm text-gray-500">{error}</p>
        </div>
      </div>
    );
  }

  if (!graphData || graphData.nodes.length === 0) {
    return (
      <div className="flex h-[calc(100vh-3.5rem)] items-center justify-center">
        <p className="text-gray-500">No graph data available. Upload and ingest documents first.</p>
      </div>
    );
  }

  return (
    <div className="relative h-[calc(100vh-3.5rem)]" ref={containerRef}>
      {/* Legend */}
      <div className="absolute top-4 left-4 z-10 rounded-lg border bg-white/90 backdrop-blur p-3 shadow-sm">
        <p className="text-xs font-semibold text-gray-700 mb-2">Legend</p>
        <div className="space-y-1">
          {Object.entries(LABEL_COLORS).map(([label, color]) => (
            <div key={label} className="flex items-center gap-2 text-xs text-gray-600">
              <span
                className="inline-block h-3 w-3 rounded-full"
                style={{ backgroundColor: color }}
              />
              {label}
            </div>
          ))}
        </div>
      </div>

      {/* Graph */}
      {/* eslint-disable @typescript-eslint/no-explicit-any */}
      <ForceGraph2D
        graphData={graphData as AnyFGGraphData}
        nodeLabel={(node: any) => (node as FGNode).name}
        nodeColor={(node: any) => {
          const n = node as FGNode;
          if (!hoveredNode) return n.color;
          return connectedIds.has(n.id) ? n.color : n.color + "33";
        }}
        nodeVal={(node: any) => (node as FGNode).val}
        linkColor={() => "#D1D5DB"}
        linkWidth={(link: any) => {
          if (!hoveredNode) return 1;
          const l = link as FGLink;
          const src = typeof l.source === "object" ? (l.source as FGNode).id : l.source;
          const tgt = typeof l.target === "object" ? (l.target as FGNode).id : l.target;
          return src === hoveredNode || tgt === hoveredNode ? 2.5 : 0.3;
        }}
        linkLabel={(link: any) => (link as FGLink).label}
        onNodeClick={(node: any) => handleNodeClick(node as FGNode)}
        onNodeHover={(node: any) => setHoveredNode((node as FGNode | null)?.id ?? null)}
        width={containerRef.current?.clientWidth}
        height={containerRef.current?.clientHeight}
        nodeCanvasObject={(node: any, ctx: CanvasRenderingContext2D, globalScale: number) => {
          const n = node as FGNode & { x: number; y: number };
          const r = Math.sqrt(n.val) * 1.5;
          ctx.beginPath();
          ctx.arc(n.x, n.y, r, 0, 2 * Math.PI);
          ctx.fillStyle = !hoveredNode || connectedIds.has(n.id) ? n.color : n.color + "33";
          ctx.fill();

          if (globalScale > 1.2) {
            const fontSize = Math.min(12 / globalScale, 4);
            ctx.font = `${fontSize}px Sans-Serif`;
            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            ctx.fillStyle = "#374151";
            ctx.fillText(n.name, n.x, n.y + r + 1);
          }
        }}
      />
      {/* eslint-enable @typescript-eslint/no-explicit-any */}

      {/* Detail sidebar */}
      {selectedNode && (
        <div className="absolute top-0 right-0 z-10 h-full w-80 border-l bg-white shadow-lg overflow-y-auto">
          <div className="flex items-center justify-between border-b px-4 py-3">
            <div>
              <span
                className="inline-block rounded-full px-2 py-0.5 text-xs font-medium text-white"
                style={{ backgroundColor: selectedNode.color }}
              >
                {selectedNode.label}
              </span>
              <h2 className="mt-1 text-sm font-semibold text-gray-900">{selectedNode.name}</h2>
            </div>
            <button
              onClick={() => { setSelectedNode(null); setNodeDetails(null); }}
              className="text-gray-400 hover:text-gray-600"
            >
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

          <div className="p-4 space-y-4">
            {!nodeDetails ? (
              <p className="text-sm text-gray-500 animate-pulse">Loading details...</p>
            ) : (
              <>
                {/* Properties */}
                <div>
                  <h3 className="text-xs font-semibold uppercase text-gray-500 mb-1">Properties</h3>
                  <dl className="space-y-1 text-sm">
                    {Object.entries(nodeDetails.properties)
                      .filter(([k]) => !["id", "pk", "label"].includes(k))
                      .map(([key, val]) => (
                        <div key={key} className="flex gap-2">
                          <dt className="font-medium text-gray-600 min-w-[80px]">{key}</dt>
                          <dd className="text-gray-800 break-all">
                            {Array.isArray(val) ? val.join(", ") : String(val ?? "")}
                          </dd>
                        </div>
                      ))}
                  </dl>
                </div>

                {/* Neighbours */}
                {nodeDetails.neighbours.length > 0 && (
                  <div>
                    <h3 className="text-xs font-semibold uppercase text-gray-500 mb-1">
                      Connections ({nodeDetails.neighbours.length})
                    </h3>
                    <ul className="space-y-1.5">
                      {nodeDetails.neighbours.map((n, i) => (
                        <li key={i} className="flex items-center gap-2 text-sm">
                          <span
                            className="inline-block h-2.5 w-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: LABEL_COLORS[n.neighbour_label] ?? "#9CA3AF" }}
                          />
                          <span className="text-gray-800">{n.neighbour_name}</span>
                          <span className="text-xs text-gray-400 ml-auto">{n.edge_label}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Navigate to file page for Document nodes */}
                {selectedNode.label === "Document" && (
                  <a
                    href={`/files`}
                    className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline"
                  >
                    View in Files
                    <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                        d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
                    </svg>
                  </a>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
