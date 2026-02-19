"""Knowledge graph endpoints for the Explorer page."""

import json

from fastapi import APIRouter, HTTPException

from api.dependencies import get_orchestrator
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get("/overview", response_model=APIResponse)
def get_graph_overview():
    """Return all vertices and edges for frontend visualization."""
    orch = get_orchestrator()
    graph = getattr(orch, "graph_repo", None)
    if not graph:
        raise HTTPException(status_code=501, detail="Knowledge graph is not configured")

    try:
        nodes = graph.run_gremlin_query(
            "g.V().project('id','label','name','pk')"
            ".by(id).by(label)"
            ".by(coalesce(values('name'), constant('')))"
            ".by(coalesce(values('pk'), constant('')))"
        )
        edges = graph.run_gremlin_query(
            "g.E().project('source','target','label')"
            ".by(outV().id()).by(inV().id()).by(label)"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Graph query failed: {e}")

    # Ensure JSON-safe serialisation
    safe = lambda d: json.loads(json.dumps(d, default=str))
    return APIResponse.ok({"nodes": safe(nodes), "edges": safe(edges)})


@router.get("/node/{node_id}", response_model=APIResponse)
def get_node_details(node_id: str, pk: str = ""):
    """Return full properties for a single node and its immediate neighbours."""
    orch = get_orchestrator()
    graph = getattr(orch, "graph_repo", None)
    if not graph:
        raise HTTPException(status_code=501, detail="Knowledge graph is not configured")

    try:
        # Fetch node properties
        lookup = f"g.V(['{pk}', '{node_id}'])" if pk else f"g.V('{node_id}')"
        props = graph.run_gremlin_query(f"{lookup}.valueMap(true)")
        if not props:
            raise HTTPException(status_code=404, detail="Node not found")

        # Fetch neighbours
        neighbours = graph.run_gremlin_query(
            f"{lookup}.bothE().project('edge_label','direction','neighbour_id','neighbour_label','neighbour_name')"
            f".by(label)"
            f".by(constant('out'))"
            f".by(otherV().id())"
            f".by(otherV().label())"
            f".by(coalesce(otherV().values('name'), constant('')))"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Graph query failed: {e}")

    safe = lambda d: json.loads(json.dumps(d, default=str))
    return APIResponse.ok({
        "properties": safe(props[0] if props else {}),
        "neighbours": safe(neighbours),
    })
