"""Category-specific Pydantic schemas for structured entity extraction.

Each document category has its own schema so `with_structured_output()` forces
the LLM to return exactly the right fields.  Missing values become ``None``.

Includes:
- NullSanitizingBase: deterministic null-placeholder cleanup via @model_validator
- compute_classification_signals: density-based advisory signals for the classifier
- Contrastive CATEGORY_BLURBS: "typically" language + "NOT" clauses for confusable pairs
"""

from __future__ import annotations

import re
from typing import Dict, List, Literal, Optional, Type

from pydantic import BaseModel, Field, model_validator


# ── Null-placeholder sanitization (deterministic) ────────────────────────────

_NULL_PLACEHOLDER_RE = re.compile(
    r'^(?:'
    r'n/?a|none|null|unknown|'
    r'not\s+(?:explicitly\s+)?(?:stated|specified|found|available|provided|'
    r'mentioned|applicable|disclosed|indicated|determined|given|present|'
    r'clearly\s+stated)|'
    r'no\s+(?:information|data)\s*(?:available|found|provided)?|'
    r'unspecified|undetermined|unavailable|not\s+applicable'
    r')\.?$',
    re.IGNORECASE,
)


class NullSanitizingBase(BaseModel):
    """Base for entity schemas: coerces LLM null-placeholder strings to None.

    Runs automatically via ``@model_validator`` when ``with_structured_output()``
    constructs the model. Defense-in-depth: ``_sanitize_entities()`` in
    ``ingest_service.py`` provides a second pass after ``model_dump()``.
    """

    @model_validator(mode="after")
    def _sanitize_null_placeholders(self):
        for field_name in self.model_fields:
            value = getattr(self, field_name)
            if isinstance(value, str):
                if _NULL_PLACEHOLDER_RE.match(value.strip()):
                    object.__setattr__(self, field_name, None)
            elif isinstance(value, list):
                cleaned = [
                    item for item in value
                    if not (isinstance(item, str) and _NULL_PLACEHOLDER_RE.match(item.strip()))
                ]
                object.__setattr__(self, field_name, cleaned if cleaned else None)
        return self


def sanitize_entities(entities: dict) -> dict:
    """Post-processing backstop: coerce null-placeholder strings to None in a dict.

    Called after ``model_dump()`` in ``_extract_and_save_entities()`` as defense-
    in-depth (catches edge cases where the model validator didn't fire, e.g.,
    LangChain returning a raw dict).
    """
    result = {}
    for key, value in entities.items():
        if isinstance(value, str) and _NULL_PLACEHOLDER_RE.match(value.strip()):
            result[key] = None
        elif isinstance(value, list):
            cleaned = [
                item for item in value
                if not (isinstance(item, str) and _NULL_PLACEHOLDER_RE.match(item.strip()))
            ]
            result[key] = cleaned if cleaned else None
        elif isinstance(value, dict):
            result[key] = sanitize_entities(value)
        else:
            result[key] = value
    return result


# ── Nested sub-models ────────────────────────────────────────────────────────

class ActionItem(NullSanitizingBase):
    """A single task extracted from meeting notes."""
    owner: Optional[str] = Field(None, description="Person responsible for the task")
    task: Optional[str] = Field(None, description="Description of the task")
    due_date: Optional[str] = Field(None, description="Due date for the task")


# ── Per-category schemas ─────────────────────────────────────────────────────

class SowCrEntities(NullSanitizingBase):
    """SOW CR — Statement of Work / Change Order."""
    client_name: Optional[str] = Field(
        None,
        description="END CLIENT — the law firm or company receiving services. "
        "Filevine, Litify, Actionstep, Neos, CasePeer are technology VENDORS, not clients.",
    )
    project_name: Optional[str] = Field(None, description="Name or description of the project/engagement")
    technologies: Optional[List[str]] = Field(None, description="Technologies or products mentioned")
    total_value: Optional[str] = Field(None, description="Total contract or project value (e.g. '$52,550.00')")
    effective_date: Optional[str] = Field(
        None,
        description="Contract start or effective date. Search signature blocks, headers, "
        "cover pages, and inline references — not only labeled date fields.",
    )
    billing_rates: Optional[Dict[str, str]] = Field(
        None,
        description="Hourly rates by role, e.g. {'Senior Director': '$325/hr'}. "
        "Search rate tables, appendices, pricing exhibits, and inline rate references.",
    )
    billing_type: Optional[Literal["Fixed Price", "Time and Materials", "Hybrid"]] = Field(
        None, description="Billing model",
    )
    key_deliverables: Optional[List[str]] = Field(None, description="Main deliverables or services")
    project_duration: Optional[str] = Field(None, description="Estimated project duration")
    parent_sow_reference: Optional[str] = Field(
        None, description="Reference to the parent SOW (name, date, or ID) — null if not a change order",
    )
    change_summary: Optional[str] = Field(
        None, description="What is changing (one sentence) — null if not a change order",
    )
    change_order_value: Optional[str] = Field(
        None, description="Amount of change order value — null if not a change order",
    )


class MsaEntities(NullSanitizingBase):
    """MSA — Master Services Agreement."""
    client_name: Optional[str] = Field(
        None, description="END CLIENT (law firm or company receiving services)",
    )
    counterparty: Optional[str] = Field(None, description="The service-provider party name")
    effective_date: Optional[str] = Field(
        None,
        description="Agreement effective date. Search signature blocks, recital paragraphs, "
        "cover pages, headers, and 'as of' clauses — not only labeled date fields.",
    )
    term_length: Optional[str] = Field(
        None,
        description="Duration of agreement (e.g. '3 years', 'until terminated'). "
        "Look in Term/Termination sections, recitals, and renewal clauses.",
    )


class MeetingNotesEntities(NullSanitizingBase):
    """Meeting Notes — minutes, transcripts, recordings."""
    client_name: Optional[str] = Field(None, description="END CLIENT if one is the subject of the meeting")
    project_name: Optional[str] = Field(None, description="Name or description of proposed engagement")
    meeting_date: Optional[str] = Field(None, description="Date of the meeting")
    attendees: Optional[List[str]] = Field(
        None,
        description="All people present or mentioned by name. Search the entire document: "
        "attendee lists, headers, action item owners, discussion participants, email recipients, "
        "and signature/footer lines. Consolidate every distinct person name found.",
    )
    agenda_items: Optional[List[str]] = Field(None, description="List of agenda topics discussed")
    action_items: Optional[List[ActionItem]] = Field(
        None,
        description="List of tasks with owner, task description, and due date. "
        "Search the entire document including inline task references, follow-up items, "
        "and next-steps sections — not only a labeled 'Action Items' section.",
    )
    decisions_made: Optional[List[str]] = Field(
        None,
        description="Key decisions recorded anywhere in the document, including inline "
        "approvals, confirmed directions, and agreed-upon approaches.",
    )
    next_meeting_date: Optional[str] = Field(None, description="Date of the next meeting if scheduled")


class ProposalEstimatesEntities(NullSanitizingBase):
    """Proposal and Estimates — RFP, RFI, estimation memo."""
    client_name: Optional[str] = Field(None, description="END CLIENT")
    project_name: Optional[str] = Field(None, description="Name or description of proposed engagement")
    proposed_value: Optional[str] = Field(None, description="Total proposed price")
    validity_period: Optional[str] = Field(None, description="How long the proposal is valid for")
    scope_summary: Optional[str] = Field(None, description="High-level scope summary")
    assumptions: Optional[List[str]] = Field(None, description="Key assumptions")
    optional_items: Optional[List[str]] = Field(None, description="Optional add-ons or alternatives")


class IndustryInsightEntities(NullSanitizingBase):
    """Industry Insight — practice & industry knowledge, training material."""
    topic: Optional[str] = Field(None, description="Subject of the training")
    client_type: Optional[str] = Field(
        None, description="Type of industry (e.g. immigration, P&C, Plaintiff Firm)",
    )
    target_audience: Optional[str] = Field(None, description="Who the training is for")
    learning_objectives: Optional[List[str]] = Field(None, description="List of learning objectives")
    technology: Optional[List[str]] = Field(None, description="Technologies referenced")
    summary: Optional[str] = Field(None, description="2-3 sentence summary")


class SolutionKnowledgeEntities(NullSanitizingBase):
    """Solution Knowledge — best practice, solution design, tech doc."""
    document_type: Optional[str] = Field(
        None, description="Best Practice, Lessons Learned, checklist, playbook, UAT",
    )
    technology: Optional[List[str]] = Field(None, description="Technologies referenced")
    client: Optional[str] = Field(None, description="Client name if applicable")
    project_type: Optional[str] = Field(None, description="Type of project")
    knowledge_source: Optional[str] = Field(
        None, description="Type of knowledge source (e.g. notes, internal lessons learned, release notes)",
    )
    target_audience: Optional[str] = Field(None, description="Who the content is for")


class ProcessWorkflowEntities(NullSanitizingBase):
    """Process Workflow — playbooks, kick-off, lessons learned."""
    process: Optional[str] = Field(
        None,
        description="Process stage (e.g. Requirement Gathering, Implementation, Configuration, Hypercare, UAT)",
    )
    solution: Optional[str] = Field(None, description="Solution or product referenced")
    technology: Optional[List[str]] = Field(None, description="Technologies referenced")
    target_system: Optional[str] = Field(None, description="Target system for the process")


class DataAssetEntities(NullSanitizingBase):
    """Data Asset — data mapping, migration best practices."""
    source_system: Optional[str] = Field(None, description="Source system in the data map / migration")
    target_system: Optional[str] = Field(None, description="Target system in the data map / migration")


class ProjectManagementEntities(NullSanitizingBase):
    """Project Management — kick-off, status, closure, retrospective."""
    client_name: Optional[str] = Field(None, description="END CLIENT")
    project_name: Optional[str] = Field(None, description="Name of the project")
    project_phase: Optional[str] = Field(
        None, description="Current phase (e.g. Kick-off, In Progress, Closure, Complete)",
    )
    project_status: Optional[str] = Field(
        None, description="Overall project status (e.g. On Track, At Risk, Complete)",
    )
    completion_date: Optional[str] = Field(None, description="Project completion or closure date")
    deliverables_status: Optional[List[str]] = Field(
        None, description="List of deliverables with their completion status",
    )
    lessons_learned: Optional[List[str]] = Field(None, description="Key lessons learned")
    sign_off_parties: Optional[List[str]] = Field(
        None, description="People or roles who signed off on the project",
    )
    technologies: Optional[List[str]] = Field(None, description="Technologies referenced")


class OtherEntities(NullSanitizingBase):
    """Other — generic fallback for uncategorized documents."""
    client_name: Optional[str] = Field(None, description="END CLIENT if identifiable")
    document_purpose: Optional[str] = Field(None, description="One-sentence purpose of the document")
    technology: Optional[List[str]] = Field(None, description="Technologies referenced")
    key_parties: Optional[List[str]] = Field(None, description="Named parties or organizations")
    key_dates: Optional[List[str]] = Field(None, description="Important dates mentioned")
    key_values: Optional[List[str]] = Field(None, description="Notable monetary values, quantities, or identifiers")
    summary: Optional[str] = Field(None, description="2-3 sentence summary")


# ── Registry: category string → Pydantic model ──────────────────────────────

CATEGORY_SCHEMAS: Dict[str, Type[NullSanitizingBase]] = {
    "SOW CR": SowCrEntities,
    "MSA": MsaEntities,
    "Meeting Notes": MeetingNotesEntities,
    "Proposal and Estimates": ProposalEstimatesEntities,
    "Industry Insight": IndustryInsightEntities,
    "Solution Knowledge": SolutionKnowledgeEntities,
    "Process Workflow": ProcessWorkflowEntities,
    "Data Asset": DataAssetEntities,
    "Project Management": ProjectManagementEntities,
    "Other": OtherEntities,
}


# ── Contrastive classification blurbs ────────────────────────────────────────

CATEGORY_BLURBS: Dict[str, str] = {
    "SOW CR": (
        "Statement of Work or Change Order. Typically a FORWARD-LOOKING contractual "
        "document that defines scope, deliverables, pricing, and timelines for work "
        "TO BE PERFORMED. Usually includes legal/contractual language (signature blocks, "
        "governing law, indemnification, binding terms). "
        "NOT: estimation memos (pre-SOW cost estimates), project completion reports "
        "(backward-looking summaries of delivered work), or proposals (pitches that "
        "may become SOWs but are not yet agreed upon)."
    ),
    "MSA": (
        "Master Service Agreement — legal terms, conditions, liability, indemnification, "
        "confidentiality, general contractual agreement between parties. "
        "Typically a standalone legal framework document, not a project-specific scope."
    ),
    "Meeting Notes": (
        "Meeting minutes, action items, discussion summaries, transcripts, "
        "or recordings of meetings."
    ),
    "Proposal and Estimates": (
        "Sales proposal, RFP response, estimation memo, or cost estimate with "
        "proposed pricing and scope. Typically a PRE-CONTRACT document: rates, hours, "
        "timelines, and deliverables are PROPOSED or ESTIMATED, not contractually "
        "committed. May include 'estimation memo', 'level of effort', 'estimate' "
        "in the title or body. Differs from SOW CR in that it typically lacks binding "
        "contractual language (no signature blocks, no governing law clauses)."
    ),
    "Industry Insight": (
        "Industry knowledge, client knowledge, training material for industry roles, "
        "practice area expertise (e.g. immigration law, insurance, plaintiff firms)."
    ),
    "Solution Knowledge": (
        "Technology best practices, solution design documents, lessons learned, "
        "technical documentation, product release notes, training material for "
        "consultants. Typically NARRATIVE content that teaches or documents knowledge. "
        "Includes documents about data topics (data gotchas, data lessons learned, "
        "data best practices) when the content is narrative/teaching rather than a "
        "tabular data artifact."
    ),
    "Process Workflow": (
        "GENERIC, REUSABLE process documentation: best practices, playbooks, "
        "templates, standard operating procedures, implementation checklists, or "
        "delivery methodology. NOT tied to one specific client or project — describes "
        "HOW work is done in general. "
        "NOT: documents for one specific named project (those are Project Management)."
    ),
    "Project Management": (
        "PROJECT-SPECIFIC operational documents for ONE named client/project: "
        "this project's kick-off deck or plan, weekly status updates, milestone "
        "tracking, or project COMPLETION/CLOSURE reports. Often names a specific "
        "client and project, tracks that project's deliverables/timeline/status. "
        "NOT: generic reusable playbooks or templates (those are Process Workflow), "
        "SOWs (forward-looking contracts), or proposals (pre-contract estimates)."
    ),
    "Data Asset": (
        "Data mapping documents, field-level mapping tables, data migration "
        "specifications, or data dictionaries. Typically a TABULAR or STRUCTURED "
        "artifact: source-to-target field mappings, column definitions, data type "
        "specifications. The document IS the data artifact itself (a mapping table, "
        "a field dictionary, a migration spreadsheet). "
        "NOT: narrative documents that DISCUSS data topics (data gotchas, data "
        "lessons learned, data best practices) — those are Solution Knowledge."
    ),
    "Other": (
        "Any document that does not clearly fit the above categories."
    ),
}


# ── Density-based classification signals (deterministic, advisory) ───────────

_LEGAL_STEMS = re.compile(
    r'\b(?:hereby|shall\b|indemnif|terminat|confidential|governing\s+law|'
    r'signature|liabilit|intellectual\s+property|warrant[iy]|covenant|'
    r'executed\s+as\s+of|authorized\s+signator)\b',
    re.IGNORECASE,
)

_PAST_MARKERS = re.compile(
    r'\b(?:completed|delivered|was\s+completed|were\s+delivered|accomplished|'
    r'achieved|lessons?\s+learned|retrospective|closure|close[- ]?out|'
    r'project\s+completion|sign[- ]?off|wrapped\s+up)\b',
    re.IGNORECASE,
)

_FUTURE_MARKERS = re.compile(
    r'\b(?:will\s+provide|will\s+deliver|shall\b|estimated|proposed|'
    r'anticipated|plan\s+to|expect\s+to|scope\s+of\s+work|'
    r'will\s+be\s+responsible)\b',
    re.IGNORECASE,
)

_ESTIMATION_MARKERS = re.compile(
    r'\b(?:estimation\s+memo|estimated\s+hours|level\s+of\s+effort|'
    r'rough\s+order|loe|hours?\s+estimate|fee\s+schedule|'
    r'cost\s+estimate|pricing\s+estimate)\b',
    re.IGNORECASE,
)

_DATA_TEACHING_TERMS = re.compile(
    r'\b(?:gotcha|lesson|best\s+practice|tip[s]?\b|common\s+mistake|'
    r'pitfall|recommendation|watch\s+out|caveat|avoid)\b',
    re.IGNORECASE,
)


def compute_classification_signals(text: str, filename: str = "") -> dict:
    """Compute density-based classification signals from document text.

    Signals are ADVISORY evidence for the LLM classifier, not hard rules.
    Density (hits / word count) is used instead of presence to avoid false
    positives from casual mentions in unrelated docs.
    """
    words = text.split()
    word_count = max(len(words), 1)

    legal_hits = len(_LEGAL_STEMS.findall(text))
    past_hits = len(_PAST_MARKERS.findall(text))
    future_hits = len(_FUTURE_MARKERS.findall(text))
    estimation_hits = len(_ESTIMATION_MARKERS.findall(text))
    data_teaching_hits = len(_DATA_TEACHING_TERMS.findall(text))

    contractual_density = round(legal_hits / word_count, 5)
    estimation_density = round(estimation_hits / word_count, 5)
    past_ratio = round(past_hits / (past_hits + future_hits + 1), 2)

    temporal = "neutral"
    if past_ratio > 0.6:
        temporal = "past"
    elif past_ratio < 0.3 and future_hits > 2:
        temporal = "future"

    structure = analyze_content_structure(text)
    data_topic_not_artifact = (
        data_teaching_hits > 3
        and not structure["is_primarily_tabular"]
        and word_count > 200
    )

    estimation_in_filename = bool(re.search(r'estimat', filename, re.IGNORECASE))

    return {
        "contractual_density": contractual_density,
        "legal_hits": legal_hits,
        "temporal_orientation": temporal,
        "past_ratio": past_ratio,
        "estimation_markers": estimation_hits,
        "estimation_density": estimation_density,
        "estimation_in_filename": estimation_in_filename,
        "data_topic_not_artifact": data_topic_not_artifact,
        "data_teaching_hits": data_teaching_hits,
    }


# ── Content structure analysis (deterministic) ───────────────────────────────

def analyze_content_structure(text: str) -> dict:
    """Deterministic analysis of document content structure.

    Returns metadata the classifier can use to distinguish tabular documents
    (spreadsheets, rate sheets) from narrative documents (SOWs, proposals).
    """
    lines = text.strip().split("\n")
    total_lines = len(lines)

    table_lines = sum(1 for l in lines if l.strip().startswith("|"))
    prose_lines = sum(1 for l in lines if l.strip() and not l.strip().startswith("|")
                      and not l.strip().startswith("#"))

    table_ratio = table_lines / max(total_lines, 1)
    has_narrative = prose_lines > 10

    avg_pipes = 0
    if table_lines > 0:
        pipe_counts = [l.count("|") for l in lines if l.strip().startswith("|")]
        avg_pipes = sum(pipe_counts) / len(pipe_counts)

    return {
        "total_lines": total_lines,
        "table_lines": table_lines,
        "prose_lines": prose_lines,
        "table_ratio": round(table_ratio, 2),
        "has_narrative": has_narrative,
        "avg_columns": round(avg_pipes / 2, 1) if avg_pipes else 0,
        "is_primarily_tabular": table_ratio > 0.5 and not has_narrative,
    }


# ── Extraction prompt builder ────────────────────────────────────────────────

def build_extraction_prompt(category: str, filename: str, text: str, char_limit: int = 20000) -> str:
    """Build the structured-extraction prompt for a given category.

    The prompt enforces anti-hallucination rules: extract only what is
    literally stated, never fabricate or infer.
    """
    schema_cls = CATEGORY_SCHEMAS.get(category, OtherEntities)
    field_descriptions = []
    for name, field_info in schema_cls.model_fields.items():
        desc = field_info.description or name
        field_descriptions.append(f"- {name}: {desc}")

    fields_block = "\n".join(field_descriptions)
    truncated = text[:char_limit]

    return (
        f"You are extracting structured entities from a '{category}' document.\n\n"
        "RULES — follow strictly:\n"
        "1. Extract ONLY information that is EXPLICITLY stated in the document text below.\n"
        "2. If a field's value is not clearly present in the text, you MUST return null for that field.\n"
        "3. Do NOT infer, guess, assume, or fabricate any values.\n"
        "4. Do NOT return strings like 'Not explicitly stated', 'N/A', 'Unknown', or 'Not found'. "
        "Use null instead.\n"
        "5. Filevine, Litify, Actionstep, Neos, and CasePeer are technology VENDORS, never clients.\n"
        "6. The client is usually the law firm or company receiving services.\n"
        "7. For list fields (attendees, parties, technologies, deliverables): search the ENTIRE "
        "document — headers, body paragraphs, tables, action item owners, signature blocks, "
        "footers. Names and items often appear scattered across sections, not in a single list.\n"
        "8. For date fields: look in headers, footers, signature blocks, version history, and "
        "inline references — not only labeled date fields.\n"
        "9. For monetary fields: look in tables, rate schedules, appendices, and inline references "
        "— not only summary sections.\n\n"
        f"The filename is: \"{filename}\" — use it as a hint for context only.\n\n"
        f"Fields to extract:\n{fields_block}\n\n"
        f"Document content:\n{truncated}\n"
    )


# ── Classification prompt builder ────────────────────────────────────────────

def build_classification_prompt(text: str, char_limit: int = 8000,
                                 file_type: str = "", filename: str = "") -> str:
    """Build the classification prompt with contrastive blurbs, disambiguation
    rules, and density-based advisory signals.
    """
    category_lines = []
    for cat, blurb in CATEGORY_BLURBS.items():
        category_lines.append(f"- {cat}: {blurb}")
    categories_block = "\n".join(category_lines)

    truncated = text[:char_limit]

    # Deterministic signals
    structure = analyze_content_structure(text)
    signals = compute_classification_signals(text, filename)

    # Build context block
    context_parts = []
    if file_type:
        context_parts.append(f"File format: {file_type}")
    if filename:
        context_parts.append(f"Filename: \"{filename}\"")

    if structure["is_primarily_tabular"]:
        context_parts.append(
            f"Content structure: primarily tabular ({structure['table_ratio']:.0%} table rows, "
            f"{structure['prose_lines']} prose lines, ~{structure['avg_columns']:.0f} columns)."
        )
    elif structure["table_lines"] > 0:
        context_parts.append(
            f"Content structure: mixed ({structure['table_ratio']:.0%} table, "
            f"{structure['prose_lines']} prose lines)"
        )
    else:
        context_parts.append(f"Content structure: narrative ({structure['prose_lines']} prose lines)")

    # Advisory signals with calibration
    signal_parts = []
    signal_parts.append(
        f"Contractual language density: {signals['contractual_density']:.4f} "
        f"({'high — typical SOW/MSA' if signals['contractual_density'] > 0.005 else 'low — typical for non-contracts'})"
    )
    signal_parts.append(
        f"Temporal orientation: {signals['temporal_orientation']} "
        f"(past ratio: {signals['past_ratio']})"
    )
    if signals["estimation_markers"] > 0 or signals["estimation_in_filename"]:
        signal_parts.append(
            f"Estimation markers: {signals['estimation_markers']} hits, "
            f"density {signals['estimation_density']:.4f}"
            f"{', estimation keyword in filename' if signals['estimation_in_filename'] else ''}"
        )
    if signals["data_topic_not_artifact"]:
        signal_parts.append(
            f"Data-topic narrative: {signals['data_teaching_hits']} teaching terms in prose "
            f"(no tabular data artifact structure detected)"
        )

    context_block = "\n".join(context_parts)
    signals_block = "\n".join(f"  - {s}" for s in signal_parts)

    return (
        "Classify this document into exactly ONE of the following categories.\n"
        "Read the full description for each category before deciding.\n\n"
        f"CATEGORIES:\n{categories_block}\n\n"
        "DISAMBIGUATION RULES (use when two categories seem to fit):\n"
        "1. SOW CR vs Proposal and Estimates: If the document has binding contractual "
        "language (signature blocks, 'hereby agree', governing law, indemnification) "
        "AND is forward-looking, it is typically SOW CR. If it presents estimates, proposed "
        "pricing, or 'level of effort' WITHOUT binding legal language, it is typically "
        "Proposal and Estimates. The word 'SOW' in the filename does not make it "
        "a SOW — estimation memos often reference SOW numbers.\n"
        "2. SOW CR vs Project Management: If the document is BACKWARD-LOOKING "
        "(describes completed work, achieved milestones, delivered items, project closure), "
        "it is typically Project Management — even if it lists deliverables and timelines. "
        "SOW CR is forward-looking (defines work TO BE performed).\n"
        "3. Data Asset vs Solution Knowledge: If the document IS a data artifact "
        "(field mapping table, data dictionary, migration spec with source/target "
        "columns), it is Data Asset. If it DISCUSSES data topics in narrative form "
        "(lessons learned, gotchas, best practices about data), it is Solution Knowledge.\n"
        "4. Project Management vs Process Workflow: If the document is for ONE specific "
        "named client/project (this project's kick-off deck, status, or closure), it is "
        "Project Management. If it is a GENERIC, REUSABLE template or playbook describing "
        "how work is done in general (not tied to one client), it is Process Workflow.\n\n"
        f"DOCUMENT CONTEXT:\n{context_block}\n\n"
        f"DETECTED SIGNALS (advisory — use as evidence, not rules):\n{signals_block}\n\n"
        f"Document content:\n{truncated}\n\n"
        "Respond with ONLY the category name (e.g., \"SOW CR\"), nothing else."
    )
