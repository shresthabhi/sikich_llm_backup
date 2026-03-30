"""Anonymization V2 pipeline: human-in-the-loop entity management.

Two modes:
  Mode 1 (Discovery): Detect PII entities in text (EntityDetectionPipeline + LLM).
                       No redaction happens. Entities go to pending review.
  Mode 2 (Redaction): Apply approved entity list to text with unique opaque placeholders.
                       Each entity gets a consistent numbered ID (e.g. [ENTITY_001]).
                       Only runs when user explicitly triggers it.
"""

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from langchain_core.documents import Document

from ..services.base_service import BaseService
from .entity_detector import EntityDetectionPipeline, Entity


# ======================================================================
# Entity Mapper — builds consistent placeholder mappings
# ======================================================================

class EntityMapper:
    """Builds consistent placeholder mappings across a redaction batch.

    Each unique entity value gets a numbered ID based on its type.
    Same value always maps to the same ID within a batch.
    """

    PREFIX_MAP = {
        "ORG": "ENTITY",
        "PERSON": "ENTITY",
        "EMAIL": "EMAIL",
        "PHONE": "PHONE",
        "DATE": "DATE",
        "ADDRESS": "ADDRESS",
        "PERCENTAGE": "PCT",
    }

    def __init__(self):
        self._counters: Dict[str, int] = {}  # prefix -> next number
        self._mapping: Dict[str, str] = {}   # original_lower -> placeholder

    def get_placeholder(self, original: str, label: str) -> str:
        """Get or create a placeholder for an entity value."""
        key = original.lower().strip()
        if key in self._mapping:
            return self._mapping[key]
        prefix = self.PREFIX_MAP.get(label, "ENTITY")
        count = self._counters.get(prefix, 0) + 1
        self._counters[prefix] = count
        placeholder = f"[{prefix}_{count:03d}]"
        self._mapping[key] = placeholder
        return placeholder

    def get_mapping(self) -> Dict[str, str]:
        """Return {placeholder: original_value} mapping for storage."""
        return {v: k for k, v in self._mapping.items()}

    def get_mapping_with_types(self) -> List[Dict[str, str]]:
        """Return list of {placeholder, original_value, prefix} for detailed storage."""
        result = []
        reverse = {v: k for k, v in self._mapping.items()}
        for placeholder, original in reverse.items():
            # Extract prefix from placeholder like [ENTITY_001]
            prefix = placeholder.strip("[]").rsplit("_", 1)[0]
            result.append({
                "placeholder": placeholder,
                "original_value": original,
                "prefix": prefix,
            })
        return result


# ======================================================================
# Anonymization Service V2
# ======================================================================

class AnonymizationServiceV2(BaseService):
    """V2 anonymization: discovery + user-approved redaction with unique opaque IDs."""

    FUZZY_THRESHOLD = 85

    def __init__(self, pipeline: Optional[EntityDetectionPipeline] = None,
                 spacy_model: str = "en_core_web_lg"):
        super().__init__("anonymization_v2")
        self.pipeline = pipeline or EntityDetectionPipeline(spacy_model=spacy_model)

    # ==================================================================
    # MODE 1: ENTITY DISCOVERY (no redaction)
    # ==================================================================

    def discover_entities(
        self,
        text: str,
        llm=None,
        existing_approved: Optional[Set[str]] = None,
        existing_dnr: Optional[Set[str]] = None,
        use_llm_extraction: bool = False,
    ) -> List[Dict[str, Any]]:
        """Detect PII entities in text without any redaction.

        Args:
            text: Raw document text.
            llm: LLM for verification.
            existing_approved: Names already in the approved redact list (skip).
            existing_dnr: Names already in the do-not-redact list (skip).
            use_llm_extraction: If True, also run _extract_llm_names() to catch
                disguised names like "Client 1". Pluggable — controlled by env var.

        Returns:
            List of dicts: [{"name": str, "label": str, "source_type": str, "confidence": float}]
        """
        existing_approved = existing_approved or set()
        existing_dnr = existing_dnr or set()
        skip_lower = {n.lower() for n in existing_approved | existing_dnr}

        # Run entity detection pipeline (with LLM verification)
        entities = self.pipeline.detect(text, llm=llm)

        # Optional: LLM name extraction (catches additional disguised names)
        if use_llm_extraction and llm:
            try:
                llm_names = self._extract_llm_names(text, llm)
                existing_texts = {e.text.lower() for e in entities}
                for name in llm_names:
                    if name.lower() not in skip_lower and name.lower() not in existing_texts:
                        idx = text.lower().find(name.lower())
                        if idx >= 0:
                            original = text[idx:idx + len(name)]
                            entities.append(Entity(
                                text=original, label="ORG",
                                start=idx, end=idx + len(name),
                                confidence=0.80, source="llm",
                            ))
                            existing_texts.add(name.lower())
                self.logger.debug(f"LLM extraction added {len(llm_names)} candidates")
            except Exception as e:
                self.logger.warning(f"LLM extraction failed (non-fatal): {e}")

        # Build result, filtering out existing approved/DNR
        seen: Dict[str, Dict[str, Any]] = {}
        for ent in entities:
            name_lower = ent.text.lower()
            if name_lower in skip_lower:
                continue
            if name_lower in seen:
                if ent.confidence > seen[name_lower]["confidence"]:
                    seen[name_lower] = {
                        "name": ent.text,
                        "label": ent.label,
                        "source_type": ent.source,
                        "confidence": ent.confidence,
                    }
            else:
                seen[name_lower] = {
                    "name": ent.text,
                    "label": ent.label,
                    "source_type": ent.source,
                    "confidence": ent.confidence,
                }

        return list(seen.values())

    def discover_names(
        self,
        text: str,
        llm=None,
        existing_approved: Optional[Set[str]] = None,
        existing_dnr: Optional[Set[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Backward-compatible wrapper around discover_entities."""
        entities = self.discover_entities(text, llm, existing_approved, existing_dnr)
        return [{"name": e["name"], "source_type": e["source_type"]} for e in entities]

    def _extract_llm_names(self, text: str, llm) -> List[str]:
        """Single fast LLM call to detect disguised and actual client/company names."""
        try:
            snippet = text[:4000]
            prompt = (
                "Analyze this document text and extract ALL client, company, vendor, and partner names.\n"
                "Include:\n"
                "1. Actual organization names mentioned as clients, vendors, or partners\n"
                "2. Disguised/coded names like 'Client 1', 'Client ABC', 'Company X', 'Vendor 1', 'Partner A'\n\n"
                "Return ONLY a JSON array of strings. If none found, return [].\n"
                "Example: [\"Acme Corp\", \"Client 1\", \"TechVenture LLC\"]\n\n"
                f"Text:\n{snippet}\n\n"
                "JSON array:"
            )
            response = llm.invoke(prompt).content.strip()
            start = response.find('[')
            end = response.rfind(']')
            if start >= 0 and end > start:
                import json
                names = json.loads(response[start:end + 1])
                return [n.strip() for n in names if isinstance(n, str) and len(n.strip()) >= 2]
            return []
        except Exception as e:
            self.logger.warning(f"LLM name detection failed: {e}")
            return []

    # ==================================================================
    # MODE 2: REDACTION (user-triggered, unique opaque placeholders)
    # ==================================================================

    def redact_text(
        self,
        text: str,
        approved_names: List[Any],
        mapper: Optional[EntityMapper] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        """Redact text using approved entities with unique opaque placeholders.

        Args:
            text: The original text to redact.
            approved_names: List of approved items (str or dict with "name"/"label").
            mapper: EntityMapper for consistent IDs across a batch. Created if None.

        Returns:
            Tuple of (redacted_text, stats_dict).
        """
        if mapper is None:
            mapper = EntityMapper()

        name_label_pairs = self._normalize_approved(approved_names)

        # Layer 1: Exact match (longest first, case-insensitive)
        text, exact_count = self._redact_exact(text, name_label_pairs, mapper)

        # Layer 2: Fuzzy match
        text, fuzzy_count = self._redact_fuzzy(text, name_label_pairs, mapper)

        # Layer 3: Financial regex (static [FINANCIAL_VALUE] placeholder)
        text, financial_count = self._redact_financial(text)

        stats = {
            "exact_matches": exact_count,
            "fuzzy_matches": fuzzy_count,
            "financial_values_redacted": financial_count,
            "total_redactions": exact_count + fuzzy_count + financial_count,
        }
        return text, stats

    def redact_documents(
        self,
        documents: List[Document],
        approved_names: List[Any],
        mapper: Optional[EntityMapper] = None,
    ) -> Tuple[List[Document], Dict[str, Any], EntityMapper]:
        """Redact a list of Documents using approved entities.

        Returns:
            Tuple of (redacted_documents, aggregate_stats, mapper).
        """
        if mapper is None:
            mapper = EntityMapper()

        redacted_docs = []
        total_stats = {
            "exact_matches": 0,
            "fuzzy_matches": 0,
            "financial_values_redacted": 0,
            "total_redactions": 0,
        }

        for doc in documents:
            redacted_text, stats = self.redact_text(
                doc.page_content, approved_names, mapper,
            )
            redacted_doc = Document(
                page_content=redacted_text,
                metadata=dict(doc.metadata),
            )
            redacted_docs.append(redacted_doc)

            for key in total_stats:
                total_stats[key] += stats[key]

        self.logger.info(
            f"Redacted {len(documents)} documents: "
            f"{total_stats['total_redactions']} total redactions"
        )
        return redacted_docs, total_stats, mapper

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _normalize_approved(self, approved: List[Any]) -> List[Tuple[str, str]]:
        """Normalize approved names to (name, label) tuples."""
        pairs = []
        for item in approved:
            if isinstance(item, dict):
                name = item.get("name", "")
                label = item.get("label", "ORG")
                if name:
                    pairs.append((name, label))
            elif isinstance(item, str):
                pairs.append((item, "ORG"))
        return pairs

    # ------------------------------------------------------------------
    # Redaction layers (using EntityMapper for unique IDs)
    # ------------------------------------------------------------------

    def _redact_exact(self, text: str, name_labels: List[Tuple[str, str]],
                      mapper: EntityMapper) -> Tuple[str, int]:
        """Layer 1: Exact regex match, longest-first, case-insensitive."""
        if not name_labels:
            return text, 0
        count = 0
        sorted_pairs = sorted(name_labels, key=lambda p: len(p[0]), reverse=True)
        for name, label in sorted_pairs:
            placeholder = mapper.get_placeholder(name, label)
            pattern = re.compile(re.escape(name), re.IGNORECASE)
            text, n = pattern.subn(placeholder, text)
            count += n
        return text, count

    def _redact_fuzzy(self, text: str, name_labels: List[Tuple[str, str]],
                      mapper: EntityMapper) -> Tuple[str, int]:
        """Layer 2: Fuzzy match against approved names."""
        if not name_labels:
            return text, 0

        try:
            from rapidfuzz import fuzz
        except ImportError:
            self.logger.warning("rapidfuzz not installed; skipping fuzzy matching")
            return text, 0

        name_lookup = {n.lower(): (n, l) for n, l in name_labels}

        words = text.split()
        count = 0
        replacements: List[Tuple[int, int, str]] = []

        pos = 0
        word_positions: List[Tuple[int, int]] = []
        for w in words:
            start = text.find(w, pos)
            end = start + len(w)
            word_positions.append((start, end))
            pos = end

        already_replaced: Set[Tuple[int, int]] = set()
        for n in (3, 2, 1):
            for i in range(len(words) - n + 1):
                start = word_positions[i][0]
                end = word_positions[i + n - 1][1]
                candidate = text[start:end]

                if any(s <= start < e or s < end <= e for s, e in already_replaced):
                    continue

                for known_key, (orig_name, label) in name_lookup.items():
                    ratio = fuzz.ratio(candidate.lower(), known_key)
                    if ratio >= self.FUZZY_THRESHOLD and candidate.lower() != known_key:
                        placeholder = mapper.get_placeholder(orig_name, label)
                        replacements.append((start, end, placeholder))
                        already_replaced.add((start, end))
                        count += 1
                        break

        for start, end, repl in sorted(replacements, key=lambda x: x[0], reverse=True):
            text = text[:start] + repl + text[end:]

        return text, count

    # Financial regex patterns
    _FINANCIAL_PATTERNS = [
        re.compile(r'\$[\d,]+\.?\d*\s*(?:million|billion|thousand|M|B|K)?', re.IGNORECASE),
        re.compile(r'USD\s*[\d,]+\.?\d*', re.IGNORECASE),
        re.compile(r'[\d,]+\.?\d*\s+dollars', re.IGNORECASE),
    ]

    FINANCIAL_PLACEHOLDER = "[FINANCIAL_VALUE]"

    def _redact_financial(self, text: str) -> Tuple[str, int]:
        """Layer 3: Financial regex — all amounts use static [FINANCIAL_VALUE]."""
        count = 0
        for pattern in self._FINANCIAL_PATTERNS:
            text, n = pattern.subn(self.FINANCIAL_PLACEHOLDER, text)
            count += n
        return text, count
