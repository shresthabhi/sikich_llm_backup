"""Anonymization pipeline: deny-list, fuzzy match, spaCy NER, financial regex."""

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from langchain_core.documents import Document

from ..services.base_service import BaseService


class AnonymizationService(BaseService):
    """Four-layer document anonymization pipeline.

    Layer 1: Known-name deny-list (exact regex, case-insensitive)
    Layer 2: Fuzzy deny-list match (rapidfuzz, ~85 % threshold)
    Layer 3: spaCy en_core_web_lg NER for unknown ORG entities
    Layer 4: Financial regex ($X,XXX.XX, $XM, USD X, etc.)

    Known names are loaded from Azure Table Storage and grow automatically
    as new ORG entities are discovered.
    """

    CLIENT_PLACEHOLDER = "[CLIENT]"
    COMPANY_PLACEHOLDER = "[COMPANY]"
    FINANCIAL_PLACEHOLDER = "[FINANCIAL_VALUE]"

    # Fuzzy match threshold (0-100)
    FUZZY_THRESHOLD = 85

    def __init__(
        self,
        table_service_client,
        known_names_table: str,
        spacy_model: str = "en_core_web_lg",
    ):
        super().__init__("anonymization_service")
        self._table_service_client = table_service_client
        self._known_names_table = known_names_table
        self._spacy_model_name = spacy_model

        self._known_names: Set[str] = set()
        self._known_names_loaded = False
        self._nlp = None  # lazy-loaded spaCy model
        self._table_client = None

    # ------------------------------------------------------------------
    # Table helpers
    # ------------------------------------------------------------------

    def _get_table_client(self):
        if self._table_client is None:
            self._table_client = self._table_service_client.create_table_if_not_exists(
                self._known_names_table,
            )
        return self._table_client

    def load_known_names(self) -> None:
        """Load known client/company names from Azure Table Storage."""
        try:
            table = self._get_table_client()
            entities = table.query_entities("PartitionKey eq 'clients'")
            self._known_names = {e["original_form"] for e in entities if e.get("original_form")}
            self._known_names_loaded = True
            self.logger.info(f"Loaded {len(self._known_names)} known names from table storage")
        except Exception as e:
            self.logger.warning(f"Could not load known names: {e}")
            self._known_names_loaded = True  # don't retry every call

    def _persist_new_names(self, names: List[str], source_file_hash: str) -> None:
        """Add newly discovered ORG names to the known_client_names table."""
        if not names:
            return
        try:
            table = self._get_table_client()
            now = datetime.now(timezone.utc).isoformat()
            for name in names:
                entity = {
                    "PartitionKey": "clients",
                    "RowKey": name.lower().strip(),
                    "original_form": name.strip(),
                    "source_file_hash": source_file_hash,
                    "added_timestamp": now,
                }
                try:
                    table.upsert_entity(entity)
                except Exception:
                    pass  # best-effort
            # Refresh in-memory cache
            self._known_names.update(n.strip() for n in names)
            self.logger.info(f"Persisted {len(names)} new names to known_client_names table")
        except Exception as e:
            self.logger.warning(f"Failed to persist new names: {e}")

    # ------------------------------------------------------------------
    # spaCy lazy loader
    # ------------------------------------------------------------------

    def _get_nlp(self):
        if self._nlp is None:
            try:
                import spacy
                self._nlp = spacy.load(self._spacy_model_name)
                self.logger.info(f"Loaded spaCy model '{self._spacy_model_name}'")
            except Exception as e:
                self.logger.error(f"Failed to load spaCy model '{self._spacy_model_name}': {e}")
                raise
        return self._nlp

    # ------------------------------------------------------------------
    # Layer 1: Known-name deny-list (exact regex)
    # ------------------------------------------------------------------

    def _redact_known_names(self, text: str) -> Tuple[str, int]:
        """Replace known client/company names with [CLIENT]. Returns (text, count)."""
        if not self._known_names:
            return text, 0

        count = 0
        # Sort by length desc to avoid partial matches (e.g. "Acme" before "Acme Corp")
        sorted_names = sorted(self._known_names, key=len, reverse=True)
        for name in sorted_names:
            pattern = re.compile(re.escape(name), re.IGNORECASE)
            text, n = pattern.subn(self.CLIENT_PLACEHOLDER, text)
            count += n
        return text, count

    # ------------------------------------------------------------------
    # Layer 2: Fuzzy deny-list match (rapidfuzz)
    # ------------------------------------------------------------------

    def _redact_fuzzy_names(self, text: str) -> Tuple[str, int]:
        """Fuzzy-match words/bigrams/trigrams against known names. Returns (text, count)."""
        if not self._known_names:
            return text, 0

        try:
            from rapidfuzz import fuzz
        except ImportError:
            self.logger.warning("rapidfuzz not installed; skipping fuzzy matching")
            return text, 0

        known_lower = {n.lower(): n for n in self._known_names}
        words = text.split()
        count = 0
        replacements: List[Tuple[int, int, str]] = []  # (start, end, replacement)

        # Build n-grams (1, 2, 3) with their character offsets
        ngrams: List[Tuple[str, int, int]] = []
        pos = 0
        word_positions: List[Tuple[int, int]] = []
        for w in words:
            start = text.find(w, pos)
            end = start + len(w)
            word_positions.append((start, end))
            pos = end

        for n in (3, 2, 1):
            for i in range(len(words) - n + 1):
                start = word_positions[i][0]
                end = word_positions[i + n - 1][1]
                candidate = text[start:end]
                ngrams.append((candidate, start, end))

        # Check each n-gram against known names
        already_replaced: Set[Tuple[int, int]] = set()
        for candidate, start, end in ngrams:
            # Skip if this span overlaps with an already-queued replacement
            if any(s <= start < e or s < end <= e for s, e in already_replaced):
                continue

            for known_key, known_orig in known_lower.items():
                ratio = fuzz.ratio(candidate.lower(), known_key)
                if ratio >= self.FUZZY_THRESHOLD and candidate.lower() != known_key:
                    # Exact matches already handled by Layer 1
                    replacements.append((start, end, self.CLIENT_PLACEHOLDER))
                    already_replaced.add((start, end))
                    count += 1
                    break

        # Apply replacements in reverse order to preserve offsets
        for start, end, repl in sorted(replacements, key=lambda x: x[0], reverse=True):
            text = text[:start] + repl + text[end:]

        return text, count

    # ------------------------------------------------------------------
    # Layer 3: spaCy NER (unknown ORG entities)
    # ------------------------------------------------------------------

    def _redact_unknown_orgs(self, text: str) -> Tuple[str, List[str]]:
        """Detect ORG entities not in the deny-list. Returns (text, new_names)."""
        try:
            nlp = self._get_nlp()
        except Exception:
            return text, []

        doc = nlp(text)
        known_lower = {n.lower() for n in self._known_names}
        new_names: List[str] = []
        replacements: List[Tuple[int, int]] = []

        for ent in doc.ents:
            if ent.label_ != "ORG":
                continue
            name = ent.text.strip()
            if not name or len(name) < 2:
                continue
            # Skip if already in deny-list or is a placeholder
            if name.lower() in known_lower:
                continue
            if name.startswith("[") and name.endswith("]"):
                continue
            new_names.append(name)
            replacements.append((ent.start_char, ent.end_char))

        # Apply replacements in reverse order
        for start, end in sorted(replacements, key=lambda x: x[0], reverse=True):
            text = text[:start] + self.COMPANY_PLACEHOLDER + text[end:]

        return text, list(set(new_names))

    # ------------------------------------------------------------------
    # Layer 4: Financial regex
    # ------------------------------------------------------------------

    # Compiled financial patterns
    _FINANCIAL_PATTERNS = [
        # $1,234,567.89 (with optional M/B/K/million/billion/thousand suffix)
        re.compile(
            r'\$[\d,]+\.?\d*\s*(?:million|billion|thousand|M|B|K)?',
            re.IGNORECASE,
        ),
        # USD 1,234.56
        re.compile(r'USD\s*[\d,]+\.?\d*', re.IGNORECASE),
        # 1,234.56 dollars
        re.compile(r'[\d,]+\.?\d*\s+dollars', re.IGNORECASE),
    ]

    def _redact_financial(self, text: str) -> Tuple[str, int]:
        """Replace financial values with [FINANCIAL_VALUE]. Returns (text, count)."""
        count = 0
        for pattern in self._FINANCIAL_PATTERNS:
            text, n = pattern.subn(self.FINANCIAL_PLACEHOLDER, text)
            count += n
        return text, count

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def anonymize_text(
        self,
        text: str,
        file_client_name: Optional[str] = None,
        source_file_hash: str = "",
    ) -> Tuple[str, Dict[str, Any]]:
        """Run the full 4-layer anonymization pipeline on a single text string.

        Args:
            text: The text to anonymize.
            file_client_name: Optional client name extracted from the file (added to deny-list).
            source_file_hash: File hash for tracking name provenance.

        Returns:
            Tuple of (anonymized_text, stats_dict).
        """
        # Ensure known names are loaded
        if not self._known_names_loaded:
            self.load_known_names()

        # If we have a file-level client name, add it to the deny-list
        if file_client_name:
            self._known_names.add(file_client_name)

        # Layer 1: Known-name deny-list
        text, names_count = self._redact_known_names(text)

        # Layer 2: Fuzzy deny-list match
        text, fuzzy_count = self._redact_fuzzy_names(text)

        # Layer 3: spaCy NER for unknown ORGs
        text, new_orgs = self._redact_unknown_orgs(text)

        # Layer 4: Financial regex
        text, financial_count = self._redact_financial(text)

        # Persist newly discovered names
        if new_orgs:
            self._persist_new_names(new_orgs, source_file_hash)

        stats = {
            "client_names_redacted": names_count,
            "fuzzy_matches": fuzzy_count,
            "unknown_orgs_detected": new_orgs,
            "unknown_orgs_count": len(new_orgs),
            "financial_values_redacted": financial_count,
        }
        return text, stats

    def anonymize_documents(
        self,
        documents: List[Document],
        file_client_name: Optional[str] = None,
        source_file_hash: str = "",
    ) -> Tuple[List[Document], Dict[str, Any]]:
        """Run full 4-layer pipeline on a list of Documents.

        Returns:
            Tuple of (anonymized_documents, aggregate_stats).
        """
        anon_docs: List[Document] = []
        total_stats: Dict[str, Any] = {
            "client_names_redacted": 0,
            "fuzzy_matches": 0,
            "unknown_orgs_detected": [],
            "unknown_orgs_count": 0,
            "financial_values_redacted": 0,
        }

        for doc in documents:
            anon_text, stats = self.anonymize_text(
                doc.page_content,
                file_client_name=file_client_name,
                source_file_hash=source_file_hash,
            )
            # Create a new Document with anonymized text but same metadata
            anon_doc = Document(
                page_content=anon_text,
                metadata=dict(doc.metadata),
            )
            anon_docs.append(anon_doc)

            # Aggregate stats
            total_stats["client_names_redacted"] += stats["client_names_redacted"]
            total_stats["fuzzy_matches"] += stats["fuzzy_matches"]
            total_stats["unknown_orgs_detected"].extend(stats["unknown_orgs_detected"])
            total_stats["unknown_orgs_count"] += stats["unknown_orgs_count"]
            total_stats["financial_values_redacted"] += stats["financial_values_redacted"]

        # Deduplicate the list of new orgs
        total_stats["unknown_orgs_detected"] = list(set(total_stats["unknown_orgs_detected"]))

        self.logger.info(
            f"Anonymized {len(documents)} documents: "
            f"{total_stats['client_names_redacted']} known-name hits, "
            f"{total_stats['fuzzy_matches']} fuzzy hits, "
            f"{total_stats['unknown_orgs_count']} new orgs, "
            f"{total_stats['financial_values_redacted']} financial values"
        )
        return anon_docs, total_stats
