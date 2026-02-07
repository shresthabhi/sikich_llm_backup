"""Azure Cosmos DB Gremlin (Graph) repository for entity-relationship storage."""

import json
from typing import Any, Dict, List, Optional

from ..utils.logger import setup_logger


class GraphRepository:
    """Manages graph operations against Azure Cosmos DB Gremlin API.

    The client is lazily initialised on first use so that the application can
    start even when graph credentials are not configured.
    """

    def __init__(
        self,
        endpoint: str,
        key: str,
        database: str = "sikich-graph-db",
        graph: str = "documents",
    ):
        self.endpoint = endpoint
        self.key = key
        self.database = database
        self.graph = graph
        self.logger = setup_logger("graph_repository")
        self._client = None

    # ------------------------------------------------------------------
    # Lazy connection
    # ------------------------------------------------------------------

    def _get_client(self):
        """Create (or return cached) Gremlin client."""
        if self._client is not None:
            return self._client

        from gremlin_python.driver import client as gremlin_client, serializer

        # Cosmos DB Gremlin endpoint uses WSS on port 443
        # Endpoint format: wss://<account>.gremlin.cosmos.azure.com:443/
        self._client = gremlin_client.Client(
            url=self.endpoint,
            traversal_source="g",
            username=f"/dbs/{self.database}/colls/{self.graph}",
            password=self.key,
            message_serializer=serializer.GraphSONSerializersV2d0(),
        )
        self.logger.info("Gremlin client connected to Cosmos DB")
        return self._client

    # ------------------------------------------------------------------
    # Low-level query execution
    # ------------------------------------------------------------------

    def run_gremlin_query(self, query: str) -> List[Any]:
        """Execute a raw Gremlin traversal and return all results."""
        client = self._get_client()
        self.logger.debug(f"Gremlin query: {query}")
        callback = client.submitAsync(query)
        result_set = callback.result()
        results = []
        for result in result_set:
            results.extend(result)
        return results

    # ------------------------------------------------------------------
    # Idempotent upsert helpers
    # ------------------------------------------------------------------

    def upsert_node(self, label: str, node_id: str, properties: Optional[Dict[str, Any]] = None) -> None:
        """Create or update a vertex with the given label, id, and properties."""
        props = properties or {}
        # Build property chain for Gremlin
        prop_chain = ""
        for k, v in props.items():
            escaped = str(v).replace("'", "\\'")
            prop_chain += f".property('{k}', '{escaped}')"

        query = (
            f"g.V('{node_id}').fold()"
            f".coalesce(unfold(), addV('{label}').property('id', '{node_id}'){prop_chain})"
            f"{prop_chain}"
        )
        self.run_gremlin_query(query)

    def upsert_edge(
        self,
        from_id: str,
        to_id: str,
        edge_label: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Create an edge if it does not already exist between two vertices."""
        props = properties or {}
        prop_chain = ""
        for k, v in props.items():
            escaped = str(v).replace("'", "\\'")
            prop_chain += f".property('{k}', '{escaped}')"

        query = (
            f"g.V('{from_id}').coalesce("
            f"outE('{edge_label}').where(inV().hasId('{to_id}')),"
            f"addE('{edge_label}').to(g.V('{to_id}')){prop_chain}"
            f")"
        )
        self.run_gremlin_query(query)

    # ------------------------------------------------------------------
    # Deletion
    # ------------------------------------------------------------------

    def delete_document_and_edges(self, file_hash: str) -> None:
        """Remove a Document vertex and all its connected edges.

        Also removes orphaned Client/Project/Technology vertices that
        no longer have any remaining edges after this document is gone.
        """
        self.logger.debug(f"Deleting graph data for document {file_hash}")
        try:
            # Drop the Document vertex (Cosmos DB automatically drops
            # edges attached to a vertex when the vertex is dropped).
            self.run_gremlin_query(f"g.V('{file_hash}').drop()")

            # Clean up orphaned vertices: Client, Project, Technology
            # that no longer have any edges.
            for label in ("Client", "Project", "Technology"):
                self.run_gremlin_query(
                    f"g.V().hasLabel('{label}')"
                    f".where(bothE().count().is(0)).drop()"
                )

            self.logger.info(f"Deleted graph data for document {file_hash}")
        except Exception as e:
            self.logger.warning(f"Failed to delete graph data for {file_hash}: {e}")

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def close(self) -> None:
        """Cleanly close the Gremlin client connection."""
        if self._client is not None:
            try:
                self._client.close()
            except Exception as e:
                self.logger.warning(f"Error closing Gremlin client: {e}")
            self._client = None
