import { apiFetch } from "./client";

export interface GraphNode {
  id: string;
  label: string;
  name: string;
  pk: string;
}

export interface GraphEdge {
  source: string;
  target: string;
  label: string;
}

export interface GraphOverview {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface NodeNeighbour {
  edge_label: string;
  direction: string;
  neighbour_id: string;
  neighbour_label: string;
  neighbour_name: string;
}

export interface NodeDetails {
  properties: Record<string, unknown>;
  neighbours: NodeNeighbour[];
}

export function fetchGraphOverview() {
  return apiFetch<GraphOverview>("/graph/overview");
}

export function fetchNodeDetails(nodeId: string, pk?: string) {
  const params = pk ? `?pk=${encodeURIComponent(pk)}` : "";
  return apiFetch<NodeDetails>(`/graph/node/${encodeURIComponent(nodeId)}${params}`);
}
