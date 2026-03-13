"""Anonymization V2 pipeline: human-in-the-loop name management.

Two modes:
  Mode 1 (Discovery): Extract candidate names from text (spaCy NER + LLM).
                       No redaction happens. Names go to pending review.
  Mode 2 (Redaction): Apply approved redact-list names to text.
                       Only runs when user explicitly triggers it.
"""

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from langchain_core.documents import Document

from ..services.base_service import BaseService


class AnonymizationServiceV2(BaseService):
    """V2 anonymization: discovery + user-approved redaction."""

    CLIENT_PLACEHOLDER = "[CLIENT]"
    FINANCIAL_PLACEHOLDER = "[FINANCIAL_VALUE]"
    FUZZY_THRESHOLD = 85

    def __init__(self, spacy_model: str = "en_core_web_lg"):
        super().__init__("anonymization_v2")
        self._spacy_model_name = spacy_model
        self._nlp = None  # lazy-loaded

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
                self.logger.error(f"Failed to load spaCy: {e}")
                raise
        return self._nlp

    # ------------------------------------------------------------------
    # Text cleaning for NER (removes noise that causes false positives)
    # ------------------------------------------------------------------

    @staticmethod
    def _clean_text_for_ner(text: str) -> str:
        """Remove noise from text before running NER.

        Only used for name discovery input. Actual redaction uses original text.
        """
        # Remove timestamps (07:33:00, 14:30)
        text = re.sub(r'\b\d{1,2}:\d{2}(?::\d{2})?\b', '', text)
        # Remove dates (01/15/2024, 2024-01-15)
        text = re.sub(r'\b\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}\b', '', text)
        text = re.sub(r'\b\d{4}[/\-]\d{1,2}[/\-]\d{1,2}\b', '', text)
        # Remove email addresses
        text = re.sub(r'\S+@\S+\.\S+', '', text)
        # Remove URLs
        text = re.sub(r'https?://\S+', '', text)
        # Remove placeholder artifacts
        text = re.sub(r'\[CLIENT\]', '', text)
        text = re.sub(r'\[COMPANY\]', '', text)
        text = re.sub(r'\[FINANCIAL_VALUE\]', '', text)
        # Remove lines with fewer than 3 alpha characters
        lines = text.split('\n')
        cleaned_lines = []
        for line in lines:
            alpha_count = sum(1 for c in line if c.isalpha())
            if alpha_count >= 3:
                cleaned_lines.append(line)
        text = '\n'.join(cleaned_lines)
        # Collapse whitespace
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    # ==================================================================
    # MODE 1: NAME DISCOVERY (no redaction)
    # ==================================================================

    def discover_names(
        self,
        text: str,
        llm=None,
        existing_approved: Optional[Set[str]] = None,
        existing_dnr: Optional[Set[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Extract candidate names from text without any redaction.

        Args:
            text: Raw document text.
            llm: Optional LLM for pattern detection.
            existing_approved: Names already in the approved redact list (skip these).
            existing_dnr: Names already in the do-not-redact list (skip these).

        Returns:
            List of dicts: [{"name": str, "source_type": "spacy"|"llm"}]
        """
        existing_approved = existing_approved or set()
        existing_dnr = existing_dnr or set()
        skip_lower = {n.lower() for n in existing_approved | existing_dnr}

        candidates: Dict[str, str] = {}  # name_lower -> source_type

        # Step 1: spaCy NER on cleaned text
        spacy_names = self._extract_spacy_names(text)
        for name in spacy_names:
            if name.lower() not in skip_lower:
                candidates[name.lower()] = "spacy"

        # Step 2: LLM name detection
        if llm:
            llm_names = self._extract_llm_names(text, llm)
            for name in llm_names:
                if name.lower() not in skip_lower and name.lower() not in candidates:
                    candidates[name.lower()] = "llm"

        result = []
        for name_lower, source_type in candidates.items():
            # Find original casing from the text
            original = self._find_original_case(text, name_lower)
            result.append({"name": original, "source_type": source_type})

        return result

    def _extract_spacy_names(self, text: str) -> List[str]:
        """Run spaCy NER on cleaned text, return ORG entity names."""
        try:
            nlp = self._get_nlp()
        except Exception:
            return []

        cleaned = self._clean_text_for_ner(text)
        # spaCy has a max length; truncate if needed
        if len(cleaned) > 100000:
            cleaned = cleaned[:100000]

        doc = nlp(cleaned)
        names = []
        for ent in doc.ents:
            if ent.label_ != "ORG":
                continue
            name = ent.text.strip()
            # Filter: must be >= 3 chars, not a placeholder
            if len(name) < 3:
                continue
            if name.startswith("[") and name.endswith("]"):
                continue
            # Filter out common false positives
            if name.upper() in {"AI", "AP", "API", "IT", "HR", "UK", "US", "EU", "UN"}:
                continue
            names.append(name)

        return list(set(names))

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
            # Parse JSON array from response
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

    @staticmethod
    def _find_original_case(text: str, name_lower: str) -> str:
        """Find the original casing of a name in text."""
        idx = text.lower().find(name_lower)
        if idx >= 0:
            return text[idx:idx + len(name_lower)]
        return name_lower

    # ==================================================================
    # MODE 2: REDACTION (user-triggered, approved names only)
    # ==================================================================

    def redact_text(
        self,
        text: str,
        approved_names: List[str],
    ) -> Tuple[str, Dict[str, Any]]:
        """Redact text using only approved names from the curated redact list.

        Args:
            text: The original text to redact.
            approved_names: List of approved names to redact.

        Returns:
            Tuple of (redacted_text, stats_dict).
        """
        # Layer 1: Exact match (longest first, case-insensitive)
        text, exact_count = self._redact_exact(text, approved_names)

        # Layer 2: Fuzzy match
        text, fuzzy_count = self._redact_fuzzy(text, approved_names)

        # Layer 3: Financial regex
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
        approved_names: List[str],
    ) -> Tuple[List[Document], Dict[str, Any]]:
        """Redact a list of Documents using approved names.

        Returns:
            Tuple of (redacted_documents, aggregate_stats).
        """
        redacted_docs = []
        total_stats = {
            "exact_matches": 0,
            "fuzzy_matches": 0,
            "financial_values_redacted": 0,
            "total_redactions": 0,
        }

        for doc in documents:
            redacted_text, stats = self.redact_text(doc.page_content, approved_names)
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
        return redacted_docs, total_stats

    # ------------------------------------------------------------------
    # Redaction layers
    # ------------------------------------------------------------------

    def _redact_exact(self, text: str, names: List[str]) -> Tuple[str, int]:
        """Layer 1: Exact regex match, longest-first, case-insensitive."""
        if not names:
            return text, 0
        count = 0
        sorted_names = sorted(names, key=len, reverse=True)
        for name in sorted_names:
            pattern = re.compile(re.escape(name), re.IGNORECASE)
            text, n = pattern.subn(self.CLIENT_PLACEHOLDER, text)
            count += n
        return text, count

    def _redact_fuzzy(self, text: str, names: List[str]) -> Tuple[str, int]:
        """Layer 2: Fuzzy match against approved names."""
        if not names:
            return text, 0

        try:
            from rapidfuzz import fuzz
        except ImportError:
            self.logger.warning("rapidfuzz not installed; skipping fuzzy matching")
            return text, 0

        names_lower = {n.lower(): n for n in names}
        words = text.split()
        count = 0
        replacements: List[Tuple[int, int, str]] = []

        # Build word positions
        pos = 0
        word_positions: List[Tuple[int, int]] = []
        for w in words:
            start = text.find(w, pos)
            end = start + len(w)
            word_positions.append((start, end))
            pos = end

        # Check n-grams (1, 2, 3)
        already_replaced: Set[Tuple[int, int]] = set()
        for n in (3, 2, 1):
            for i in range(len(words) - n + 1):
                start = word_positions[i][0]
                end = word_positions[i + n - 1][1]
                candidate = text[start:end]

                if any(s <= start < e or s < end <= e for s, e in already_replaced):
                    continue

                for known_key in names_lower:
                    ratio = fuzz.ratio(candidate.lower(), known_key)
                    if ratio >= self.FUZZY_THRESHOLD and candidate.lower() != known_key:
                        replacements.append((start, end, self.CLIENT_PLACEHOLDER))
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

    def _redact_financial(self, text: str) -> Tuple[str, int]:
        """Layer 3: Financial regex."""
        count = 0
        for pattern in self._FINANCIAL_PATTERNS:
            text, n = pattern.subn(self.FINANCIAL_PLACEHOLDER, text)
            count += n
        return text, count
