"""LLM-driven dynamic entity/relationship extraction into the Gremlin graph."""

import json
from typing import Any, Dict, List, Optional

from langchain_core.documents import Document
from langchain_openai import AzureChatOpenAI

from ..repositories.graph_repository import GraphRepository
from ..utils.logger import setup_logger


class DynamicGraphExtractor:
    """
    Extracts entities and relationships from document chunks using an LLM,
    then upserts them into the Cosmos DB Gremlin graph.

    Runs chunk-by-chunk for fine granularity. Deduplicates across chunks
    by using consistent node IDs ({label}_{normalized_name}).

    Coexists with the existing structured extraction (_populate_graph):
    - Existing: Client, Project, Technology, Document vertices
    - This class: Person, Organization, Location, Concept, etc.
    - Linking edge: MENTIONED_IN (entity → Document)
    """

    EXTRACTION_PROMPT = """You are an expert at extracting knowledge graph data from text.

Analyze this text excerpt and extract:
1. Named entities (people, organizations, locations, concepts, products, technologies, dates, monetary values)
2. Relationships between those entities

Return ONLY valid JSON in this exact structure:
{{
  "entities": [
    {{"id": "unique_snake_case_id", "label": "EntityType", "name": "Human Readable Name", "properties": {{}}}}
  ],
  "relationships": [
    {{"from_id": "entity_id", "to_id": "entity_id", "type": "RELATIONSHIP_TYPE", "properties": {{}}}}
  ]
}}

Rules:
- Entity labels: Person, Organization, Project, Technology, Location, Concept, Product, Date, Value
- Relationship types: WORKS_FOR, LOCATED_IN, PART_OF, USES, INVOLVES, RELATED_TO, REQUIRES, BELONGS_TO
- IDs: lowercase, underscores only, prefixed with label (e.g., person_john_smith, org_microsoft)
- Only extract explicitly mentioned, unambiguous entities
- If no entities found, return {{"entities": [], "relationships": []}}

Text:
{chunk_text}"""

    def __init__(self, llm: AzureChatOpenAI, graph_repo: GraphRepository):
        self.llm = llm
        self.graph_repo = graph_repo
        self.logger = setup_logger("dynamic_graph_extractor")

    def extract_and_upsert(
        self, chunks: List[Document], file_hash: str
    ) -> Dict[str, int]:
        """
        Process all chunks for a document, deduplicate entities across chunks,
        then upsert into the graph.

        Args:
            chunks: Document chunks from the vector store / file processor.
            file_hash: The document's hash (used as the Document vertex ID).

        Returns:
            Stats dict: {entities_upserted, relationships_upserted, chunks_processed, errors}
        """
        # Accumulate entities across chunks (last-write-wins for properties)
        all_entities: Dict[str, Dict] = {}
        all_relationships: List[Dict] = []
        errors = 0

        for chunk in chunks:
            result = self._extract_from_chunk(chunk.page_content)
            if result is None:
                errors += 1
                continue
            for entity in result.get("entities", []):
                eid = entity.get("id")
                if eid:
                    all_entities[eid] = entity
            all_relationships.extend(result.get("relationships", []))

        # Upsert entity vertices + MENTIONED_IN edges to the Document vertex
        entities_upserted = 0
        for eid, entity in all_entities.items():
            try:
                self.graph_repo.upsert_node(
                    label=entity["label"],
                    node_id=eid,
                    properties={
                        "name": entity["name"],
                        "source_document": file_hash,
                        **entity.get("properties", {}),
                    },
                )
                self.graph_repo.upsert_edge(
                    from_id=eid,
                    to_id=file_hash,
                    edge_label="MENTIONED_IN",
                    from_pk=entity["label"],
                    to_pk="Document",
                )
                entities_upserted += 1
            except Exception as e:
                self.logger.warning(f"Failed to upsert entity {eid}: {e}")
                errors += 1

        # Upsert inter-entity relationships
        relationships_upserted = 0
        for rel in all_relationships:
            from_id = rel.get("from_id")
            to_id = rel.get("to_id")
            rel_type = rel.get("type")
            if not (from_id and to_id and rel_type):
                continue
            # Skip if either endpoint wasn't successfully extracted
            if from_id not in all_entities or to_id not in all_entities:
                continue
            try:
                self.graph_repo.upsert_edge(
                    from_id=from_id,
                    to_id=to_id,
                    edge_label=rel_type,
                    from_pk=all_entities[from_id]["label"],
                    to_pk=all_entities[to_id]["label"],
                    properties=rel.get("properties", {}),
                )
                relationships_upserted += 1
            except Exception as e:
                self.logger.warning(
                    f"Failed to upsert edge {from_id} -{rel_type}-> {to_id}: {e}"
                )
                errors += 1

        self.logger.info(
            f"Dynamic graph for {file_hash[:8]}: "
            f"{entities_upserted} entities, {relationships_upserted} relationships, "
            f"{len(chunks)} chunks, {errors} errors"
        )
        return {
            "entities_upserted": entities_upserted,
            "relationships_upserted": relationships_upserted,
            "chunks_processed": len(chunks),
            "errors": errors,
        }

    def _extract_from_chunk(self, text: str) -> Optional[Dict[str, Any]]:
        """
        Call LLM to extract entities/relationships from a single chunk.
        Caps chunk text at 1500 chars to stay within token budget.
        Returns parsed dict or None on failure.
        """
        try:
            prompt = self.EXTRACTION_PROMPT.format(chunk_text=text[:1500])
            response = self.llm.invoke(prompt)
            return self._parse_response(response.content)
        except Exception as e:
            self.logger.warning(f"LLM extraction failed for chunk: {e}")
            return None

    def _parse_response(self, raw: str) -> Dict[str, Any]:
        """Parse JSON from LLM response with brace-search fallback."""
        try:
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(raw[start:end])
        except Exception:
            pass
        return {"entities": [], "relationships": []}
