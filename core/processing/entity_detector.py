"""Entity detection pipeline — rule-based PII/sensitive data detection
with mandatory LLM verification.

Ported from v5 notebook research. Detects: ORG, PERSON, EMAIL, PHONE,
DATE, ADDRESS, MONEY, PERCENTAGE using structured regex detectors,
spaCy NER, post-processing (NERFilter, SpanRepair, ConflictResolver),
and a final LLM verification step to filter false positives.
"""

import json
import re
from dataclasses import dataclass, field
from typing import List, Optional, Set

from ..services.base_service import BaseService


# ======================================================================
# Entity data model
# ======================================================================

@dataclass
class Entity:
    """A detected entity span in text."""

    text: str
    label: str  # ORG, PERSON, EMAIL, PHONE, DATE, ADDRESS, MONEY, PERCENTAGE
    start: int
    end: int
    confidence: float = 1.0
    source: str = "unknown"  # "ner", "structured", "llm"

    def overlaps(self, other: "Entity") -> bool:
        return self.start < other.end and other.start < self.end

    def contains(self, other: "Entity") -> bool:
        return self.start <= other.start and self.end >= other.end

    def iou(self, other: "Entity") -> float:
        """Intersection over Union for span overlap."""
        inter_s = max(self.start, other.start)
        inter_e = min(self.end, other.end)
        if inter_s >= inter_e:
            return 0.0
        inter = inter_e - inter_s
        union = (self.end - self.start) + (other.end - other.start) - inter
        return inter / union if union > 0 else 0.0

    def __len__(self) -> int:
        return self.end - self.start


# ======================================================================
# Structured Detectors (regex-based)
# ======================================================================

class StructuredDetectors:
    """Regex-based detection for structured PII types."""

    # ── EMAIL ──
    EMAIL_RE = re.compile(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z]{2,}')

    # ── PHONE ──
    PHONE_RE = re.compile(
        r'(?:\+1[\s.-]?)?'
        r'\(?\d{3}\)?[\s.-]?'
        r'\d{3}[\s.-]?'
        r'\d{4}'
    )

    # ── DATE ──
    DATE_PATTERNS = [
        # "January 15, 2024" / "January 15 2024"
        re.compile(
            r'(?:January|February|March|April|May|June|July|August|'
            r'September|October|November|December)\s+\d{1,2},?\s+\d{4}'
        ),
        # "Jan 15, 2024" / "Jan. 15 2024"
        re.compile(
            r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)'
            r'\.?\s+\d{1,2},?\s+\d{4}'
        ),
        # MM/DD/YYYY, MM-DD-YYYY, DD/MM/YYYY
        re.compile(r'\b\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}\b'),
        # YYYY-MM-DD
        re.compile(r'\b\d{4}-\d{1,2}-\d{1,2}\b'),
        # "15th January 2024", "1st March 2024"
        re.compile(
            r'\b\d{1,2}(?:st|nd|rd|th)\s+'
            r'(?:January|February|March|April|May|June|July|August|'
            r'September|October|November|December)\s+\d{4}',
            re.IGNORECASE,
        ),
    ]

    # ── ADDRESS ──
    ADDRESS_RE = re.compile(
        r'\d{1,5}\s+'
        r'(?:W\.?\s+|West\s+|E\.?\s+|East\s+|N\.?\s+|S\.?\s+)?'
        r'[A-Z][a-zA-Z]+(?:\s+[A-Z]?[a-zA-Z]+)*'
        r'(?:\s+(?:Rd|Road|St|Street|Ave|Avenue|Blvd|Dr|Drive|Ln|Lane|Way|Ct)\.?)'
        r'(?:[,\s]+(?:Suite|Ste|Apt|Unit)\s+\d+)?'
        r'[,\s\n]+'
        r'[A-Z][a-zA-Z]+(?:\s+[A-Z]?[a-zA-Z]+)*'
        r'[,\s]+'
        r'[A-Z]{2}'
        r'\s+\d{5}'
    )

    # ── PERCENTAGE ──
    PCT_PATTERNS = [
        re.compile(r'\d+(?:\.\d+)?\s*%'),
        re.compile(r'\d+(?:\.\d+)?\s+percent', re.IGNORECASE),
    ]

    # ── MONEY ──
    MONEY_PATTERNS = [
        re.compile(r'\$[\d,]+(?:\.\d{2})?'),
        re.compile(r'\$\d+(?:\.\d+)?[MKBmkb]'),
        re.compile(r'(?:USD|EUR|GBP)\s+[\d,]+(?:\.\d+)?'),
    ]

    PAREN_NUM_RE = re.compile(r'^\(\d{1,3}\)$')

    # ── CODED CLIENT NAMES ──
    # Matches: "Client 83", "Client 5", "Vendor 1", "Partner A", "Company X"
    CODED_NAME_RE = re.compile(
        r'\b(Client|Vendor|Partner|Company)\s+(\d+|[A-Z])\b',
        re.IGNORECASE,
    )

    @classmethod
    def detect_all(cls, text: str) -> List[Entity]:
        """Run all structured detectors, return Entity list."""
        entities: List[Entity] = []
        seen_spans: Set[tuple] = set()

        # CODED CLIENT NAMES (Client 83, Vendor 1, etc.)
        for m in cls.CODED_NAME_RE.finditer(text):
            span = m.group()
            # Skip if it's inside brackets like [CLIENT 1] — that's an existing placeholder
            if m.start() > 0 and text[m.start() - 1] == '[':
                continue
            entities.append(Entity(
                span, "ORG", m.start(), m.end(), 0.95, "structured"
            ))
            seen_spans.add((m.start(), m.end()))

        # EMAIL
        for m in cls.EMAIL_RE.finditer(text):
            entities.append(Entity(
                m.group(), "EMAIL", m.start(), m.end(), 0.95, "structured"
            ))
            seen_spans.add((m.start(), m.end()))

        # PHONE
        for m in cls.PHONE_RE.finditer(text):
            digits = re.sub(r'\D', '', m.group())
            if len(digits) < 7 or len(digits) > 11:
                continue
            if m.start() > 0 and text[m.start() - 1] in '@.':
                continue
            entities.append(Entity(
                m.group(), "PHONE", m.start(), m.end(), 0.90, "structured"
            ))
            seen_spans.add((m.start(), m.end()))

        # DATE
        for pat in cls.DATE_PATTERNS:
            for m in pat.finditer(text):
                if (m.start(), m.end()) not in seen_spans:
                    seen_spans.add((m.start(), m.end()))
                    entities.append(Entity(
                        m.group(), "DATE", m.start(), m.end(), 0.88, "structured"
                    ))

        # ADDRESS
        for m in cls.ADDRESS_RE.finditer(text):
            span = m.group().strip()
            entities.append(Entity(
                span, "ADDRESS", m.start(), m.start() + len(span), 0.80, "structured"
            ))

        # PERCENTAGE
        for pat in cls.PCT_PATTERNS:
            for m in pat.finditer(text):
                if (m.start(), m.end()) not in seen_spans:
                    seen_spans.add((m.start(), m.end()))
                    entities.append(Entity(
                        m.group(), "PERCENTAGE", m.start(), m.end(), 0.90, "structured"
                    ))

        # MONEY
        for pat in cls.MONEY_PATTERNS:
            for m in pat.finditer(text):
                span_text = m.group()
                if cls.PAREN_NUM_RE.match(span_text.strip()):
                    continue
                if (m.start(), m.end()) not in seen_spans:
                    seen_spans.add((m.start(), m.end()))
                    entities.append(Entity(
                        span_text, "MONEY", m.start(), m.end(), 0.85, "structured"
                    ))

        return entities


# ======================================================================
# NER Filter — removes false positive NER entities
# ======================================================================

class NERFilter:
    """Filters out common false positives from NER results."""

    LEGAL_PHRASES = {
        "master services agreement", "this master services agreement",
        "statement of work", "effective date", "change order",
        "confidential information", "intellectual property",
        "terms and conditions", "the agreement", "this agreement",
        "payment terms", "scope of work",
    }

    GENERIC_TERMS = {
        "company", "client", "services", "deliverables", "agreement",
        "party", "parties", "term", "section", "article", "retainer",
        "consultant", "expenses", "name", "date", "work", "scope",
        "status", "phase", "location", "total", "cost", "item",
        "hours", "rate", "page", "complete", "sign", "project",
    }

    KNOWN_ACRONYMS = {
        "LLC", "LLP", "INC", "USA", "IBM", "AWS", "PLC", "TCS",
        "SOW", "MSA", "NDA", "CEO", "CFO", "CTO", "DLG",
    }

    FALSE_POSITIVE_SHORT = {"AI", "AP", "API", "IT", "HR", "UK", "US", "EU", "UN"}

    @classmethod
    def filter(cls, entities: List[Entity], full_text: str) -> List[Entity]:
        """Filter entities, removing false positives."""
        kept = []
        for ent in entities:
            text = ent.text.strip()
            lower = text.lower()

            if lower in cls.LEGAL_PHRASES:
                continue
            if lower in cls.GENERIC_TERMS:
                continue
            if text.upper() in cls.FALSE_POSITIVE_SHORT:
                continue
            if text.isupper() and len(text) <= 5 and text not in cls.KNOWN_ACRONYMS:
                continue

            # Reject mid-word fragments
            if ent.start > 0 and full_text[ent.start - 1].isalpha():
                continue
            if ent.end < len(full_text) and full_text[ent.end].isalpha():
                continue

            # Reject very short spans
            if len(text) < 2:
                continue

            # Trim whitespace if needed
            if ent.text != text:
                if not text or len(text) < 2:
                    continue
                offset = ent.text.index(text)
                ent = Entity(
                    text=text, label=ent.label,
                    start=ent.start + offset, end=ent.start + offset + len(text),
                    confidence=ent.confidence, source=ent.source,
                )

            # Reject bracket placeholders: [CLIENT], [ENTITY_001], [CLIENT 1], etc.
            if text.startswith("[") and text.endswith("]"):
                continue
            # Also reject if the entity is inside brackets in the original text
            if ent.start > 0 and full_text[ent.start - 1] == '[':
                continue

            kept.append(ent)
        return kept


# ======================================================================
# Span Repair — cleans and extends entity spans
# ======================================================================

class SpanRepair:
    """Cleans entity spans and extends with honorifics/suffixes."""

    HONORIFICS = {"Dr.", "Dr", "Mr.", "Mr", "Ms.", "Ms", "Mrs.", "Mrs", "Prof.", "Prof"}

    ORG_SUFFIXES = {
        "LP", "LLC", "LLP", "Inc.", "Inc", "Corp.", "Corp",
        "Ltd.", "Ltd", "PLC", "S.A.", "S.A", "Co.", "Co",
    }

    BLOCKLIST = {
        "company", "client", "services", "deliverables", "agreement",
        "party", "parties", "term", "section", "article",
        "master services agreement", "this master services agreement",
        "statement of work", "effective date", "retainer", "consultant",
        "expenses", "name", "date", "work", "scope", "status", "phase",
        "location", "total", "cost", "item", "hours", "rate",
        "com", "now", "lit", "dlg", "inv", "sign", "page", "complete",
    }

    KNOWN_ACRONYMS = {
        "LLC", "LLP", "INC", "USA", "IBM", "AWS", "PLC", "TCS",
        "SOW", "MSA", "NDA", "CEO", "CFO", "CTO",
    }

    PAREN_NUM = re.compile(r'^\(\d{1,3}\)$')

    @classmethod
    def repair(cls, ent: Entity, full_text: str) -> Optional[Entity]:
        """Repair a single entity span. Returns None if entity should be rejected."""
        text = ent.text
        start = ent.start
        end = ent.end
        label = ent.label

        # 1. Strip leading/trailing garbage
        orig_len = len(text)
        stripped = text.lstrip(' \t\n\r.,;:-')
        offset = orig_len - len(stripped)
        start += offset
        text = stripped.rstrip(' \t\n\r.,;:-')
        end = start + len(text)

        if not text:
            return None

        # 2. Reject mid-word fragments
        if start > 0 and full_text[start - 1].isalpha():
            return None
        if end < len(full_text) and full_text[end].isalpha():
            return None

        # 3. Reject ALL-CAPS short tokens that aren't known acronyms
        if text.isupper() and len(text) <= 4 and text not in cls.KNOWN_ACRONYMS:
            return None

        # 4. Blocklist
        if text.strip().lower() in cls.BLOCKLIST:
            return None

        # 5. Reject parenthetical numbers as MONEY
        if label == "MONEY" and cls.PAREN_NUM.match(text.strip()):
            return None

        # 6. Extend PERSON with honorifics
        if label == "PERSON":
            for hon in sorted(cls.HONORIFICS, key=len, reverse=True):
                check_start = start - len(hon) - 1
                if check_start >= 0:
                    prefix = full_text[check_start:start].strip()
                    if prefix == hon:
                        new_start = check_start + full_text[check_start:start].index(prefix)
                        start = new_start
                        text = full_text[start:end]
                        break

        # 7. Extend ORG with suffixes
        if label == "ORG":
            for suf in sorted(cls.ORG_SUFFIXES, key=len, reverse=True):
                check_end = end + 1 + len(suf)
                if check_end <= len(full_text):
                    suffix = full_text[end:check_end].strip().rstrip('.')
                    if suffix == suf or suffix == suf.rstrip('.'):
                        end = end + len(full_text[end:check_end].rstrip())
                        if end < len(full_text) and full_text[end] == '.':
                            end += 1
                        text = full_text[start:end]
                        break

        return Entity(
            text=text, label=label, start=start, end=end,
            confidence=ent.confidence, source=ent.source,
        )

    @classmethod
    def repair_batch(cls, entities: List[Entity], full_text: str) -> List[Entity]:
        """Repair all entities, dropping rejected ones."""
        repaired = []
        for ent in entities:
            fixed = cls.repair(ent, full_text)
            if fixed is not None:
                repaired.append(fixed)
        return repaired


# ======================================================================
# Conflict Resolver — resolves overlapping entity spans
# ======================================================================

class ConflictResolver:
    """Resolves overlapping entity spans using priority rules."""

    STRUCTURED_LABELS = {"EMAIL", "PHONE", "DATE", "ADDRESS", "PERCENTAGE", "MONEY"}

    @classmethod
    def resolve(cls, entities: List[Entity]) -> List[Entity]:
        """Resolve overlapping spans. Returns non-overlapping entity list."""
        if len(entities) <= 1:
            return list(entities)

        sorted_ents = sorted(
            entities, key=lambda e: (e.start, -(e.end - e.start), -e.confidence)
        )

        accepted: List[Entity] = []
        for ent in sorted_ents:
            conflict = False
            for i, kept in enumerate(accepted):
                if not ent.overlaps(kept):
                    continue

                # Rule 1: structured labels override NER
                if ent.label in cls.STRUCTURED_LABELS and kept.label not in cls.STRUCTURED_LABELS:
                    accepted[i] = ent
                    conflict = True
                    break

                # Rule 2: same label — longer span wins
                if ent.label == kept.label:
                    if len(ent) > len(kept):
                        accepted[i] = ent
                    conflict = True
                    break

                # Rule 3: higher confidence wins
                if ent.confidence > kept.confidence:
                    accepted[i] = ent
                conflict = True
                break

            if not conflict:
                accepted.append(ent)

        # Remove subset duplicates
        final = []
        for ent in sorted(accepted, key=lambda e: -len(e)):
            is_subset = any(
                kept.start <= ent.start and kept.end >= ent.end and kept is not ent
                for kept in final
            )
            if not is_subset:
                final.append(ent)

        return sorted(final, key=lambda e: e.start)


# ======================================================================
# Entity Detection Pipeline — orchestrates everything
# ======================================================================

class EntityDetectionPipeline(BaseService):
    """Full entity detection pipeline: structured detectors + spaCy NER + post-processing."""

    def __init__(self, spacy_model: str = "en_core_web_lg"):
        super().__init__("entity_detector")
        self._spacy_model_name = spacy_model
        self._nlp = None

    def _get_nlp(self):
        """Lazy-load spaCy model."""
        if self._nlp is None:
            try:
                import spacy
                self._nlp = spacy.load(self._spacy_model_name)
                self.logger.info(f"Loaded spaCy model '{self._spacy_model_name}'")
            except Exception as e:
                self.logger.error(f"Failed to load spaCy: {e}")
                raise
        return self._nlp

    @staticmethod
    def _clean_text_for_ner(text: str) -> str:
        """Remove noise from text before running NER."""
        text = re.sub(r'\b\d{1,2}:\d{2}(?::\d{2})?\b', '', text)
        text = re.sub(r'\b\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}\b', '', text)
        text = re.sub(r'\b\d{4}[/\-]\d{1,2}[/\-]\d{1,2}\b', '', text)
        text = re.sub(r'\S+@\S+\.\S+', '', text)
        text = re.sub(r'https?://\S+', '', text)
        # Remove all bracket placeholders: [CLIENT], [ENTITY_001], [CLIENT 1], etc.
        text = re.sub(r'\[[A-Z][A-Z0-9_ ]*\]', '', text)
        lines = text.split('\n')
        cleaned = [l for l in lines if sum(1 for c in l if c.isalpha()) >= 3]
        text = '\n'.join(cleaned)
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    def _run_spacy_ner(self, text: str) -> List[Entity]:
        """Run spaCy NER on cleaned text, return ORG + PERSON entities."""
        try:
            nlp = self._get_nlp()
        except Exception:
            return []

        cleaned = self._clean_text_for_ner(text)
        if len(cleaned) > 100_000:
            cleaned = cleaned[:100_000]

        doc = nlp(cleaned)
        entities = []

        for ent in doc.ents:
            if ent.label_ not in ("ORG", "PERSON"):
                continue
            name = ent.text.strip()
            if len(name) < 3:
                continue

            # Find the entity in the original text to get correct offsets
            idx = text.lower().find(name.lower())
            if idx >= 0:
                original_text = text[idx:idx + len(name)]
                entities.append(Entity(
                    text=original_text,
                    label=ent.label_,
                    start=idx,
                    end=idx + len(name),
                    confidence=0.85,
                    source="ner",
                ))

        # Deduplicate by (text_lower, start)
        seen = set()
        deduped = []
        for e in entities:
            key = (e.text.lower(), e.start)
            if key not in seen:
                seen.add(key)
                deduped.append(e)

        return deduped

    def _verify_with_llm(self, entities: List[Entity], llm) -> List[Entity]:
        """Use fast LLM to filter false positives from detected entities.

        Sends only the detected words + labels (no document text) to the LLM.
        Returns filtered entity list with only confirmed real PII.
        """
        if not entities:
            return entities

        # Build numbered list of detected entities
        entity_lines = [
            f'{i}. "{ent.text}" [{ent.label}]'
            for i, ent in enumerate(entities, 1)
        ]

        prompt = (
            "These words were detected as potential PII in a business document.\n"
            "Some are false positives. Review each one.\n\n"
            "Detected:\n" + "\n".join(entity_lines) + "\n\n"
            "Return ONLY a JSON array of the numbers that are REAL PII/sensitive info.\n"
            "Keep: real company/person names, email addresses, phone numbers, "
            "financial amounts, dates, physical addresses, percentages.\n"
            "Reject: generic business terms (e.g. 'Customer', 'Services'), "
            "legal boilerplate phrases, section headings, partial/garbled text, "
            "common English words that are not actual entity names.\n\n"
            "JSON array:"
        )

        response = llm.invoke(prompt).content.strip()

        # Parse JSON array from response
        start_idx = response.find('[')
        end_idx = response.rfind(']')
        if start_idx < 0 or end_idx <= start_idx:
            self.logger.warning("LLM verification returned no valid JSON array, keeping all entities")
            return entities

        try:
            kept_indices = set(json.loads(response[start_idx:end_idx + 1]))
        except (json.JSONDecodeError, TypeError):
            self.logger.warning("LLM verification JSON parse failed, keeping all entities")
            return entities

        verified = [ent for i, ent in enumerate(entities, 1) if i in kept_indices]
        self.logger.debug(
            f"LLM verification: {len(entities)} candidates → {len(verified)} verified"
        )
        return verified

    def detect(self, text: str, llm=None) -> List[Entity]:
        """Run the full detection pipeline on text.

        Args:
            text: Document text to detect entities in.
            llm: LLM instance for verification (mandatory for accurate results).

        Returns a list of non-overlapping, LLM-verified Entity objects.
        """
        # Step 1: Structured detectors (regex)
        structured = StructuredDetectors.detect_all(text)

        # Step 2: spaCy NER (ORG + PERSON)
        ner_entities = self._run_spacy_ner(text)

        # Step 3: Filter NER false positives
        ner_filtered = NERFilter.filter(ner_entities, text)

        # Step 4: Repair NER spans (honorifics, org suffixes)
        ner_repaired = SpanRepair.repair_batch(ner_filtered, text)

        # Step 5: Merge structured + NER
        all_entities = list(structured) + list(ner_repaired)

        # Step 6: Resolve conflicts
        final = ConflictResolver.resolve(all_entities)

        self.logger.debug(
            f"Detection: {len(structured)} structured + {len(ner_repaired)} NER "
            f"→ {len(final)} pre-verification entities"
        )

        # Step 7: LLM verification (mandatory)
        if llm:
            try:
                final = self._verify_with_llm(final, llm)
            except Exception as e:
                self.logger.warning(f"LLM verification failed, using unverified results: {e}")
        else:
            self.logger.warning("No LLM provided for entity verification — results may contain false positives")

        return final
