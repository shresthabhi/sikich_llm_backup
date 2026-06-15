"""Tool definitions for the RAG Agent with Pydantic schemas"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from langchain_core.tools import tool


# =============================================================================
# Pydantic Input Schemas
# =============================================================================

class SearchDocsInput(BaseModel):
    """Input schema for search_documents tool"""
    query: str = Field(description="The search query to find relevant documents")
    k: int = Field(default=10, description="Number of results to return (1-50)", ge=1, le=50)
    file_filter: Optional[str] = Field(default=None, description="Optional filename filter to search within specific files")
    exhaustive: bool = Field(default=False, description="Set to True for 'list all' or 'what have we done' queries — overrides k to 40 to maximize coverage")
    doc_category: Optional[str] = Field(default=None, description="Filter by document category: SOW, MSA, Change Order, Meeting Notes, NDA, Proposal, Invoice, Data Map, Risk Register, Training Material")


class ListFilesInput(BaseModel):
    """Input schema for list_files tool"""
    tags: Optional[List[str]] = Field(default=None, description="Optional list of tags to filter files by")


class GetFileInfoInput(BaseModel):
    """Input schema for get_file_info tool"""
    filename: Optional[str] = Field(default=None, description="The filename to get info for")
    file_hash: Optional[str] = Field(default=None, description="The file hash to get info for (alternative to filename)")


class CompareDocsInput(BaseModel):
    """Input schema for compare_documents tool"""
    query: str = Field(description="The comparison query (e.g., 'compare revenue figures')")
    file_names: List[str] = Field(description="List of filenames to compare (2-5 files)", min_length=2, max_length=5)


class SummarizeDocInput(BaseModel):
    """Input schema for summarize_document tool"""
    filename: str = Field(description="The filename of the document to summarize")
    summary_type: str = Field(
        default="brief",
        description="Type of summary: 'brief' (1-2 sentences), 'detailed' (paragraph), or 'bullets' (key points)"
    )


class ListTemplatesInput(BaseModel):
    """Input schema for list_templates tool"""
    pass  # No parameters needed


class GenerateDocumentInput(BaseModel):
    """Input schema for generate_document tool"""
    template_id: str = Field(
        description="Template ID to use (e.g., 'sow_staff_augmentation_v1'). "
                    "Use list_templates tool first if unsure."
    )
    variables: Dict[str, Any] = Field(
        description="Dictionary of template variables. "
                    "Required fields depend on template. "
                    "Example: {'client_name': 'Acme Corp', 'application_name': 'Salesforce'}"
    )
    output_format: str = Field(
        default="docx",
        description="Output format: 'docx' or 'pdf'"
    )


class ExtractSOWVariablesInput(BaseModel):
    """Input schema for extract_sow_variables tool"""
    filename: str = Field(description="The filename of the reference SOW document to extract variables from")
    focus_area: str = Field(
        default="billing and scope",
        description=(
            "Area to focus extraction on: "
            "'billing and scope' (default — services, hours, rates, scope items, out-of-scope), "
            "'project summary' (project name, client, objectives, timeline, stakeholders), "
            "'financial terms' (total value, payment schedule, billing rate, milestones), "
            "or any custom area description"
        )
    )
    template_id: Optional[str] = Field(
        default=None,
        description=(
            "Optional template ID. When provided, extraction is constrained to "
            "the EXACT variable names + types defined in that template's schema. "
            "Strongly recommended when the goal is to generate a new document — "
            "ensures the returned dict drops straight into generate_document with "
            "no key-name drift."
        )
    )


class ParseTemplateVariablesInput(BaseModel):
    """Input schema for parse_template_variables tool"""
    template_id: str = Field(description="Target template ID. Use list_templates if unsure.")
    user_text: str = Field(
        description="Free-form text where the user described variable values "
                    "(e.g. 'client is Acme, app Salesforce, 60 hours senior dev at $200/hr')."
    )


class ExtractDocumentStructureInput(BaseModel):
    """Input schema for extract_document_structure tool"""
    filename: str = Field(description="Filename of the document to extract section structure from")
    include_content_preview: bool = Field(default=False, description="Include 150-char text preview per section")


class GetPrecomputedSummaryInput(BaseModel):
    """Input schema for get_precomputed_summary tool"""
    file_hash: Optional[str] = Field(default=None, description="The file hash to look up")
    filename: Optional[str] = Field(default=None, description="The filename to look up (alternative to file_hash)")


class RunGraphQueryInput(BaseModel):
    """Input schema for run_graph_query tool"""
    gremlin_query: str = Field(description="A Gremlin traversal query to execute against the knowledge graph (e.g., \"g.V().hasLabel('Client').valueMap(true)\")")


class ClientOverviewInput(BaseModel):
    """Input schema for get_client_overview tool"""
    client_name: str = Field(description="Client name to look up")


class FindSimilarProjectsInput(BaseModel):
    """Input schema for find_similar_projects tool"""
    technology: str = Field(description="Technology name (e.g. 'Dynamics 365', 'Salesforce')")


# =============================================================================
# Tool Registry (populated by orchestrator at runtime)
# =============================================================================

_orchestrator = None


def set_orchestrator(orchestrator):
    """Set the orchestrator instance for tools to use"""
    global _orchestrator
    _orchestrator = orchestrator


def get_orchestrator():
    """Get the orchestrator instance"""
    if _orchestrator is None:
        raise RuntimeError("Orchestrator not set. Call set_orchestrator() first.")
    return _orchestrator


# =============================================================================
# Process-wide anonymized mode flag (keyed by invocation ID)
# =============================================================================

import threading

# Maps invocation_id -> bool. Each agent invocation gets a unique ID.
# Thread-safe because dict operations in CPython are atomic under the GIL,
# and each invocation writes its own key.
_anon_invocations: dict = {}
_anon_invocations_lock = threading.Lock()

# The current invocation ID for each thread (set by agent_executor before tools run)
_current_invocation_id = threading.local()


def set_anonymized_mode(value: bool, invocation_id: str = None):
    """Register anonymized mode for an invocation.

    Called by agent_executor with a unique invocation_id per request.
    The invocation_id is also stored in thread-local so tools in ANY thread
    spawned by ToolNode's executor can look it up — as long as they call
    _bind_invocation_to_thread first.
    """
    if invocation_id:
        with _anon_invocations_lock:
            if value:
                _anon_invocations[invocation_id] = True
            else:
                _anon_invocations.pop(invocation_id, None)
        _current_invocation_id.id = invocation_id
    else:
        # Legacy fallback — clear thread-local
        _current_invocation_id.id = None


def bind_invocation_to_thread(invocation_id: str):
    """Bind an invocation ID to the current thread (called from ToolNode wrapper)."""
    _current_invocation_id.id = invocation_id


def _is_anonymized_mode() -> bool:
    """Check if the current invocation is in anonymized mode."""
    inv_id = getattr(_current_invocation_id, 'id', None)
    return _anon_invocations.get(inv_id, False) if inv_id else False


# =============================================================================
# Helpers
# =============================================================================


def _file_is_anonymized(f: dict) -> bool:
    """Check if a file has been anonymized (has anonymization processing version)."""
    pv = f.get('processing_versions', {})
    if isinstance(pv, str):
        import json
        try:
            pv = json.loads(pv)
        except (ValueError, TypeError):
            pv = {}
    return bool(pv.get('anonymization'))


def _strip_sensitive_metadata(info: dict) -> dict:
    """Remove sensitive fields from file metadata in anonymized mode."""
    safe = dict(info)
    for key in ('client_name', 'short_summary', 'long_summary',
                'extracted_entities', 'blob_name', 'tags'):
        safe.pop(key, None)
    return safe


def _get_graph_repo():
    """Get the appropriate graph repo — anon_graph_repo in anonymized mode, graph_repo otherwise."""
    orch = get_orchestrator()
    if _is_anonymized_mode():
        repo = getattr(orch, 'anon_graph_repo', None)
        if not repo:
            return None
        return repo
    return getattr(orch, 'graph_repo', None)


def _anon_search(query: str, k: int, file_filter: str = None):
    """Search using advanced retriever with anonymized_only flag when in anon mode."""
    orch = get_orchestrator()
    anonymized_only = _is_anonymized_mode()
    if hasattr(orch, 'advanced_retriever') and orch.advanced_retriever:
        return orch.advanced_retriever.retrieve(
            query, k=k, file_filter=file_filter, anonymized_only=anonymized_only,
        )
    # No advanced retriever — in anonymized mode, return empty (no unfiltered fallback)
    if anonymized_only:
        return []
    return orch.vector_store.similarity_search(query, k=k)


# =============================================================================
# Tool Definitions
# =============================================================================

@tool(args_schema=SearchDocsInput)
def search_documents(query: str, k: int = 10, file_filter: Optional[str] = None, exhaustive: bool = False, doc_category: Optional[str] = None) -> Dict[str, Any]:
    """
    Search through indexed documents using semantic similarity.

    Use this tool to find relevant information in the document collection.
    Returns the most relevant document chunks with their sources.

    For "list all" / "what have we done" / coverage queries, set exhaustive=True
    to override k and return up to 40 results for maximum coverage.

    Use doc_category to filter by document type (SOW, MSA, Meeting Notes, etc.).
    """
    orchestrator = get_orchestrator()
    anonymized_only = _is_anonymized_mode()

    # exhaustive mode overrides k for maximum coverage
    effective_k = 40 if exhaustive else k

    # Use advanced retriever if available (hybrid search + optional reranking)
    if hasattr(orchestrator, 'advanced_retriever') and orchestrator.advanced_retriever:
        docs = orchestrator.advanced_retriever.retrieve(
            query, k=effective_k, file_filter=file_filter, anonymized_only=anonymized_only,
            doc_category=doc_category,
        )
        file_filter = None  # already applied inside retrieve()
    elif anonymized_only:
        # No advanced retriever in anonymized mode — return empty, no unfiltered fallback
        docs = []
    else:
        docs = orchestrator.vector_store.similarity_search(query, k=effective_k)

    # Filter by filename if specified (fallback path)
    if file_filter:
        docs = [d for d in docs if file_filter.lower() in d.metadata.get('original_filename', '').lower()]

    # In anonymized mode, pre-redact chunk content + filenames BEFORE returning
    # to the agent so the LLM never sees raw PII. Builds a per-call redaction
    # map from approved names + runtime entity detection over the chunks.
    chunk_redaction_map: Dict[str, str] = {}
    if anonymized_only:
        try:
            from .agent_executor import _build_redaction_map, _apply_redaction, _extend_redaction_map_from_text
            approved = []
            if hasattr(orchestrator, "name_list_service") and orchestrator.name_list_service:
                approved = orchestrator.name_list_service.get_approved_names_with_labels()
            chunk_redaction_map = _build_redaction_map(approved)
            entity_pipeline = getattr(orchestrator, "entity_pipeline", None)
            if entity_pipeline:
                combined = "\n".join(d.page_content for d in docs)[:50000]
                _extend_redaction_map_from_text(chunk_redaction_map, combined, entity_pipeline)
        except Exception:
            chunk_redaction_map = {}

    def _scrub(text: str) -> str:
        if anonymized_only and chunk_redaction_map and text:
            from .agent_executor import _apply_redaction
            return _apply_redaction(text, chunk_redaction_map)
        return text

    # Format results (suppress view_url in anonymized mode)
    results = []
    for doc in docs:
        file_hash = doc.metadata.get('file_hash', '')
        page = doc.metadata.get('page', None)
        view_url = None
        if file_hash and not anonymized_only:
            view_url = orchestrator.get_document_view_url(file_hash, page=page)

        raw_filename = doc.metadata.get('original_filename', 'Unknown')
        results.append({
            'filename': _scrub(raw_filename) if anonymized_only else raw_filename,
            'page': page if page is not None else 'N/A',
            'content': _scrub(doc.page_content),
            'file_hash': file_hash,
            'view_url': view_url
        })

    return {
        'results': results,
        'count': len(results),
        'query': query,
        'exhaustive_mode': exhaustive
    }


@tool(args_schema=ListFilesInput)
def list_files(tags: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    List all available files in the document collection.

    Use this tool to see what documents are available for querying.
    Can filter by tags to find specific categories of documents.
    """
    orchestrator = get_orchestrator()
    anonymized_only = _is_anonymized_mode()

    files = orchestrator.list_files(tags=tags)

    # In anonymized mode, only show files that have been anonymized
    if anonymized_only:
        files = [f for f in files if _file_is_anonymized(f)]

    # Format for display
    file_list = []
    for idx, f in enumerate(files):
        display_filename = f.get('original_filename', 'Unknown')

        # In anonymized mode, use anonymized blob name — never fall back to
        # original_filename, which may contain the real client name.
        if anonymized_only:
            anon_blob = f.get('anonymized_blob_name', '')
            if anon_blob and '_anon_' in anon_blob:
                display_filename = anon_blob.split('_anon_', 1)[1]
            else:
                # Safe fallback: sequential label, no real name leakage
                display_filename = f"Document_{idx + 1:03d}"

        entry = {
            'filename': display_filename,
            'file_type': f.get('file_type', 'Unknown'),
            'size_kb': round(f.get('file_size', 0) / 1024, 2),
            'tags': f.get('tags', []),
            'upload_date': f.get('upload_timestamp', '')[:10] if f.get('upload_timestamp') else 'Unknown',
            'file_hash': f.get('file_hash', '')
        }
        if anonymized_only:
            entry = _strip_sensitive_metadata(entry)
        file_list.append(entry)

    return {
        'files': file_list,
        'total_count': len(file_list),
        'filter_tags': tags
    }


@tool(args_schema=GetFileInfoInput)
def get_file_info(filename: Optional[str] = None, file_hash: Optional[str] = None) -> Dict[str, Any]:
    """
    Get detailed metadata about a specific file.

    Use this tool to get information about a document including its size,
    upload date, tags, and chunk count. Specify either filename or file_hash.
    """
    orchestrator = get_orchestrator()

    if not filename and not file_hash:
        return {'error': 'Must provide either filename or file_hash'}

    # Get all files and search
    all_files = orchestrator.list_files()

    target_file = None
    for f in all_files:
        if file_hash and f.get('file_hash') == file_hash:
            target_file = f
            break
        if filename and filename.lower() in f.get('original_filename', '').lower():
            target_file = f
            break

    if not target_file:
        return {'error': f'File not found: {filename or file_hash}'}

    anonymized_only = _is_anonymized_mode()

    # In anonymized mode, block access to un-anonymized files
    if anonymized_only and not _file_is_anonymized(target_file):
        return {'error': 'This file has not been anonymized yet. Only anonymized files are accessible in this mode.'}

    view_url = None
    if not anonymized_only:
        view_url = orchestrator.get_document_view_url(target_file.get('file_hash', ''))

    result = {
        'filename': target_file.get('original_filename', 'Unknown'),
        'file_type': target_file.get('file_type', 'Unknown'),
        'size_bytes': target_file.get('file_size', 0),
        'size_kb': round(target_file.get('file_size', 0) / 1024, 2),
        'tags': target_file.get('tags', []),
        'upload_timestamp': target_file.get('upload_timestamp', ''),
        'chunk_count': len(target_file.get('chunk_ids', [])),
        'file_hash': target_file.get('file_hash', ''),
        'blob_name': target_file.get('blob_name', ''),
        'status': target_file.get('status', 'Unknown'),
        'client_name': target_file.get('client_name', ''),
        'short_summary': target_file.get('short_summary', ''),
        'long_summary': target_file.get('long_summary', ''),
        'extracted_entities': target_file.get('extracted_entities', {}),
        'view_url': view_url
    }

    if anonymized_only:
        result = _strip_sensitive_metadata(result)

    return result


@tool(args_schema=CompareDocsInput)
def compare_documents(query: str, file_names: List[str]) -> Dict[str, Any]:
    """
    Compare information across multiple documents.

    Use this tool when you need to find and compare specific information
    across different documents. Useful for comparing reports, analyzing
    differences, or finding common themes.
    """
    orchestrator = get_orchestrator()
    anonymized_only = _is_anonymized_mode()

    # Search for relevant content in each specified file
    comparison_results = {}
    all_sources = []

    for filename in file_names:
        # Search within this specific file using file_filter with a large candidate
        # pool so we reliably get chunks even when many files are in the index.
        # k=50 fetches 50 candidates globally then filters to this file; we take
        # the top 3 most relevant chunks for the comparison context.
        docs = _anon_search(query, k=50, file_filter=filename)
        file_docs = docs[:3]

        if file_docs:
            file_hash = file_docs[0].metadata.get('file_hash', '')
            comparison_results[filename] = {
                'found': True,
                'relevant_chunks': [
                    {
                        'content': d.page_content[:500],
                        'page': d.metadata.get('page', 'N/A')
                    }
                    for d in file_docs
                ],
                'chunk_count': len(file_docs)
            }

            # Add to sources (suppress view_url in anonymized mode)
            for doc in file_docs:
                page = doc.metadata.get('page', None)
                view_url = None
                if file_hash and not anonymized_only:
                    view_url = orchestrator.get_document_view_url(file_hash, page=page)
                all_sources.append({
                    'filename': doc.metadata.get('original_filename', 'Unknown'),
                    'page': page if page is not None else 'N/A',
                    'snippet': doc.page_content[:200],
                    'file_hash': file_hash,
                    'view_url': view_url
                })
        else:
            comparison_results[filename] = {
                'found': False,
                'relevant_chunks': [],
                'chunk_count': 0
            }

    # LLM-powered structured comparison
    file_texts = {}
    for fname, data in comparison_results.items():
        if data['found']:
            file_texts[fname] = "\n".join(c['content'] for c in data['relevant_chunks'])

    comparison_table = None
    if len(file_texts) >= 2:
        try:
            orchestrator_for_llm = get_orchestrator()
            col_headers = " | ".join(file_texts.keys())
            doc_sections = "\n\n".join(
                f"Document: {name}\n{text}" for name, text in file_texts.items()
            )
            comparison_prompt = (
                f'Compare these {len(file_texts)} documents on the topic: "{query}"\n\n'
                f"{doc_sections}\n\n"
                f"Return a structured comparison as a markdown table with columns:\n"
                f"| Aspect | {col_headers} | Key Difference |\n\n"
                f"Focus on factual differences. Include at least 5 comparison aspects."
            )
            response = orchestrator_for_llm.llm.invoke(comparison_prompt)
            comparison_table = response.content
        except Exception:
            pass  # Fall back to raw chunks if LLM call fails

    result = {
        'query': query,
        'files_compared': file_names,
        'comparison': comparison_results,
        'sources': all_sources,
    }
    if comparison_table:
        result['comparison_table'] = comparison_table

    return result


@tool(args_schema=SummarizeDocInput)
def summarize_document(filename: str, summary_type: str = "brief") -> Dict[str, Any]:
    """
    Generate a comprehensive summary of a specific document.

    Use this tool to get an overview of a document's contents.
    Summary types:
    - 'brief': 2-3 sentence overview capturing document type, subject, and purpose
    - 'detailed': Full paragraph covering parties, scope, key terms, and outcomes
    - 'bullets': Structured key points organized by category
    """
    orchestrator = get_orchestrator()

    anonymized_only = _is_anonymized_mode()

    # Find the file
    all_files = orchestrator.list_files()
    target_file = None

    for f in all_files:
        if filename.lower() in f.get('original_filename', '').lower():
            target_file = f
            break

    if not target_file:
        return {'error': f'File not found: {filename}'}

    # In anonymized mode, block un-anonymized files
    if anonymized_only and not _file_is_anonymized(target_file):
        return {'error': 'This file has not been anonymized yet. Only anonymized files can be summarized in this mode.'}

    # Get more chunks for better coverage (respects anonymized mode)
    docs = _anon_search(
        f"summary overview purpose scope content from {target_file['original_filename']}",
        k=20
    )

    # Filter to only chunks from this file
    file_docs = [d for d in docs if d.metadata.get('file_hash') == target_file.get('file_hash')]

    if not file_docs:
        return {
            'error': 'No content found for this file',
            'filename': target_file.get('original_filename')
        }

    # Sort by page number if available for better context
    file_docs.sort(key=lambda x: x.metadata.get('page', 0) or 0)

    # Combine content for summarization
    combined_content = "\n\n".join([d.page_content for d in file_docs])

    # Improved prompts with better structure
    prompts = {
        "brief": f"""Analyze this document and provide a concise 2-3 sentence summary that captures:
1. The document type and purpose (e.g., "This is a Statement of Work for...")
2. The key parties involved (e.g., "...between Sikich and Client X...")
3. The main deliverable or outcome

Document content:
{combined_content[:4000]}

Summary:""",

        "detailed": f"""Provide a comprehensive summary of this document covering:

1. **Document Type**: What kind of document is this? (SOW, proposal, report, etc.)
2. **Parties Involved**: Who are the key stakeholders or parties?
3. **Purpose**: What is the main objective of this document?
4. **Scope**: What does it cover? What are the key deliverables?
5. **Key Details**: Important specifics like numbers, rates, timelines, or terms
6. **Outcome**: What is the expected result or next steps?

Document content:
{combined_content[:5000]}

Detailed Summary:""",

        "bullets": f"""Extract the key points from this document in a structured bullet format:

**Document Overview:**
- Document type and purpose

**Parties & Contacts:**
- Key stakeholders involved

**Scope & Deliverables:**
- What is included in scope
- Key deliverables or milestones

**Key Terms:**
- Important numbers, rates, or timelines
- Notable conditions or requirements

**Out of Scope (if mentioned):**
- What is explicitly excluded

Document content:
{combined_content[:5000]}

Key Points:"""
    }

    prompt = prompts.get(summary_type, prompts["brief"])

    # Generate summary using LLM
    response = orchestrator.llm.invoke(prompt)

    # Get view URL (suppress in anonymized mode)
    anonymized_only = _is_anonymized_mode()
    view_url = None
    if not anonymized_only:
        view_url = orchestrator.get_document_view_url(target_file.get('file_hash', ''))

    return {
        'filename': target_file.get('original_filename'),
        'summary_type': summary_type,
        'summary': response.content,
        'chunks_analyzed': len(file_docs),
        'file_hash': target_file.get('file_hash', ''),
        'view_url': view_url
    }


@tool(args_schema=ListTemplatesInput)
def list_templates() -> Dict[str, Any]:
    """
    List all available document templates.

    Use this tool to see what types of documents can be generated
    (SOWs, proposals, reports, etc.).
    """
    orchestrator = get_orchestrator()

    if not hasattr(orchestrator, 'template_manager') or not orchestrator.template_manager:
        return {'error': 'Template system not initialized'}

    templates = orchestrator.template_manager.list_templates()

    return {
        'templates': templates,
        'count': len(templates)
    }


@tool(args_schema=GenerateDocumentInput)
def generate_document(
    template_id: str,
    variables: Dict[str, Any],
    output_format: str = "docx"
) -> Dict[str, Any]:
    """
    Generate a new document from a template.

    Use this tool to create SOWs, proposals, reports, etc.
    The system will:
    1. Validate the template exists
    2. Check all required variables are provided
    3. Generate the document
    4. Upload to blob storage
    5. Return download URL

    IMPORTANT: Make sure to gather all required variables first.
    Use the template's variable definitions to know what to ask for.
    """
    orchestrator = get_orchestrator()

    if not hasattr(orchestrator, 'document_generator') or not orchestrator.document_generator:
        return {'error': 'Document generation system not initialized'}

    # Generate document
    result = orchestrator.document_generator.generate(
        template_id=template_id,
        variables=variables,
        output_format=output_format,
        client_name=variables.get('client_name')
    )

    if result['success']:
        # Store metadata
        orchestrator.store_generated_document_metadata(result)

    return result


@tool(args_schema=ExtractSOWVariablesInput)
def extract_sow_variables(filename: str, focus_area: str = "billing and scope", template_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Extract template variables from an existing document.

    Use this tool when a user wants to create a new document "similar to" or "like"
    an existing one. Supports a focus_area parameter to control what is extracted:
    - 'billing and scope' (default): services, hours, rates, scope items, out-of-scope
    - 'project summary': project name, client, objectives, timeline, stakeholders
    - 'financial terms': total value, payment schedule, billing rate, milestones
    - any other string: generic extraction for that topic area

    The user then only needs to provide what's different (e.g., new client name).
    """
    import json
    orchestrator = get_orchestrator()
    anonymized_only = _is_anonymized_mode()

    # Find the file
    all_files = orchestrator.list_files()
    target_file = None

    for f in all_files:
        if filename.lower() in f.get('original_filename', '').lower():
            target_file = f
            break

    if not target_file:
        return {'error': f'File not found: {filename}'}

    # In anonymized mode, block un-anonymized files
    if anonymized_only and not _file_is_anonymized(target_file):
        return {'error': 'This file has not been anonymized yet. Only anonymized files are accessible in this mode.'}

    # Search query tailored to focus area (respects anonymized mode)
    focus_queries = {
        "billing and scope": "services hours roles rates client scope deliverables",
        "project summary": "project name objectives timeline milestones stakeholders client",
        "financial terms": "total value payment schedule billing rate invoicing milestones budget",
    }
    search_query_base = focus_queries.get(focus_area.lower(), focus_area)

    docs = _anon_search(
        f"{search_query_base} in {target_file['original_filename']}",
        k=15
    )

    # Filter to only chunks from this file
    file_docs = [d for d in docs if d.metadata.get('file_hash') == target_file.get('file_hash')]

    if not file_docs:
        return {
            'error': 'No content found for extraction',
            'filename': target_file.get('original_filename')
        }

    # Sort by page for better context
    file_docs.sort(key=lambda x: x.metadata.get('page', 0) or 0)
    combined_content = "\n\n".join([d.page_content for d in file_docs])

    # Build extraction prompt dynamically. If template_id given, override
    # focus-area prompt with template-schema-aligned extraction so the
    # returned dict can be passed straight to generate_document.
    template_schema_obj = None
    if template_id:
        try:
            template_schema_obj = orchestrator.template_manager.get_template(template_id)
        except Exception:
            template_schema_obj = None

    if template_schema_obj:
        import json as _json
        var_lines = []
        for v in template_schema_obj.variables:
            req = " (REQUIRED)" if v.required else " (optional)"
            var_lines.append(f'  "{v.name}": <{v.type}>{req} — {v.description}')
        schema_block = "{\n" + ",\n".join(var_lines) + "\n}"
        extraction_prompt = f"""Extract variable values from the document for the template '{template_id}'.

Document Content:
{combined_content[:6000]}

Return a single JSON object using ONLY these exact keys and types:
{schema_block}

Rules:
- Use the EXACT key names above. Do not invent new keys.
- Use null for any field you cannot find in the document.
- For 'number' type, return numeric values (not strings).
- For 'array' type, return JSON arrays following the item schema.
- For 'date' type, return YYYY-MM-DD.

Return ONLY the JSON object, no explanation or markdown formatting."""
    elif focus_area.lower() == "billing and scope":
        extraction_prompt = f"""Analyze this document and extract billing and scope variables.

Document Content:
{combined_content[:6000]}

Extract and return a JSON object with these fields (use null if not found):
{{
    "application_name": "The software/platform being implemented",
    "service_description": "Brief description of services being provided",
    "services": [
        {{"role": "Role name", "hours": number, "hourly_rate": number}}
    ],
    "total_hours": "Sum of all hours (calculate if possible)",
    "total_cost": "Total cost (calculate: sum of hours * rate for each role)",
    "scope_items": ["List of in-scope items/deliverables"],
    "out_of_scope": ["List of items explicitly out of scope"],
    "client_responsibilities": ["List of client responsibilities"]
}}

Return ONLY the JSON object, no explanation or markdown formatting."""

    elif focus_area.lower() == "project summary":
        extraction_prompt = f"""Analyze this document and extract project summary information.

Document Content:
{combined_content[:6000]}

Extract and return a JSON object with these fields (use null if not found):
{{
    "project_name": "Name of the project or engagement",
    "client_name": "Client organization name",
    "objectives": ["List of project objectives"],
    "timeline": "Project duration or key dates",
    "milestones": ["List of key milestones"],
    "stakeholders": ["List of key stakeholders or roles"]
}}

Return ONLY the JSON object, no explanation or markdown formatting."""

    elif focus_area.lower() == "financial terms":
        extraction_prompt = f"""Analyze this document and extract financial terms.

Document Content:
{combined_content[:6000]}

Extract and return a JSON object with these fields (use null if not found):
{{
    "total_value": "Total contract or engagement value",
    "payment_schedule": "How and when payments are made",
    "billing_rate": "Hourly, daily, or fixed billing rate",
    "milestones": ["Payment milestones if applicable"],
    "currency": "Currency used (USD, EUR, etc.)",
    "invoicing_terms": "Net 30, upon completion, etc."
}}

Return ONLY the JSON object, no explanation or markdown formatting."""

    else:
        extraction_prompt = f"""Analyze this document and extract information related to: {focus_area}

Document Content:
{combined_content[:6000]}

Extract all relevant information about "{focus_area}" and return a structured JSON object.
Include any key values, lists, or structured data you find related to this topic.

Return ONLY the JSON object, no explanation or markdown formatting."""

    response = orchestrator.llm.invoke(extraction_prompt)

    # Parse the response
    try:
        content = response.content.strip()
        # Remove markdown code blocks if present
        if content.startswith('```'):
            content = content.split('```')[1]
            if content.startswith('json'):
                content = content[4:]
        extracted = json.loads(content)
    except json.JSONDecodeError:
        extracted = {"raw_extraction": response.content}

    # Get view URL (suppress in anonymized mode)
    anonymized_only = _is_anonymized_mode()
    view_url = None
    if not anonymized_only:
        view_url = orchestrator.get_document_view_url(target_file.get('file_hash', ''))

    return {
        'filename': target_file.get('original_filename'),
        'focus_area': focus_area,
        'extracted_variables': extracted,
        'file_hash': target_file.get('file_hash', ''),
        'view_url': view_url,
        'chunks_analyzed': len(file_docs),
        'message': f'Variables extracted from reference document (focus: {focus_area}). Use these as defaults for the new document. Ask the user what they want to change (typically: client name, contact info, any specific modifications).'
    }


@tool(args_schema=ParseTemplateVariablesInput)
def parse_template_variables(template_id: str, user_text: str) -> Dict[str, Any]:
    """
    Parse free-form user text into a typed variable dict aligned to a template's schema.

    Use BEFORE generate_document when the user gave variable values in plain
    English in chat. Returns {var_name: value} dict matching the template's
    EXACT keys + types — drops straight into generate_document.

    Catches the chat-path bug where free-text variable entry was "couldn't
    decipher": the LLM previously invented arbitrary key names that did not
    match the template, so generate_document silently dropped them.

    Returns:
        {
            "template_id": str,
            "parsed_variables": dict,   # aligned to template schema
            "missing_required": [str],  # required fields still empty
            "unknown_in_text": [str],   # mentions in user_text that don't map
        }
    """
    import json as _json
    orchestrator = get_orchestrator()

    template = orchestrator.template_manager.get_template(template_id)
    if not template:
        return {'error': f'Template not found: {template_id}'}

    var_lines = []
    for v in template.variables:
        req = " (REQUIRED)" if v.required else " (optional)"
        var_lines.append(f'  "{v.name}": <{v.type}>{req} — {v.description}')
    schema_block = "{\n" + ",\n".join(var_lines) + "\n}"

    prompt = f"""Parse the user's text into typed template variables.

Template: {template.name} ({template_id})
User text:
\"\"\"
{user_text}
\"\"\"

Return a single JSON object using ONLY these EXACT keys and types:
{schema_block}

Rules:
- Use the EXACT key names above. Do NOT invent new keys. Do NOT rename.
- Omit keys the user didn't mention (leave them out entirely; do not use null).
- For 'number' type, return numeric values, not strings.
- For 'array' type, return JSON arrays matching the item schema.
- For 'date' type, return YYYY-MM-DD format.
- If the user mentioned something that doesn't map to any field, ignore it.

Return ONLY the JSON object, no explanation or markdown formatting."""

    response = orchestrator.llm.invoke(prompt)
    content = response.content.strip()
    if content.startswith('```'):
        content = content.split('```')[1]
        if content.startswith('json'):
            content = content[4:]

    try:
        parsed = _json.loads(content)
        if not isinstance(parsed, dict):
            parsed = {}
    except _json.JSONDecodeError:
        parsed = {}

    # Drop any keys the LLM hallucinated outside the schema
    known = {v.name for v in template.variables}
    cleaned = {k: v for k, v in parsed.items() if k in known}

    # Identify missing required + unknown
    is_valid, missing = orchestrator.template_manager.validate_variables(template_id, cleaned)
    unknown = sorted(set(parsed.keys()) - known)

    return {
        'template_id': template_id,
        'parsed_variables': cleaned,
        'missing_required': missing if not is_valid else [],
        'unknown_in_text': unknown,
        'ready_to_generate': is_valid,
        'message': (
            f'Parsed {len(cleaned)} variable(s) for template {template_id}. '
            + (f'Ready to call generate_document.' if is_valid
               else f'Still missing: {missing}. Ask the user for these before generating.')
        ),
    }


@tool(args_schema=ExtractDocumentStructureInput)
def extract_document_structure(filename: str, include_content_preview: bool = False) -> Dict[str, Any]:
    """
    Extract the section outline (table of contents) of any document from chunk header metadata.

    No LLM call, no blob download. Reads H1/H2/H3 header metadata written by SmartChunker
    during indexing. Use before generating a similar document to understand its structure,
    or when a user asks "what sections does this document have?".

    If the document has no headers (indexed before SmartChunker, or plain text), returns
    has_structure=False with a suggestion to reprocess.
    """
    import json as _json

    orchestrator = get_orchestrator()
    anonymized_only = _is_anonymized_mode()

    # Step 1: Resolve filename to file_hash
    all_files = orchestrator.list_files()
    target_file = None
    for f in all_files:
        if filename.lower() in f.get('original_filename', '').lower():
            target_file = f
            break

    if not target_file:
        return {'error': f'File not found: {filename}'}

    # In anonymized mode, block un-anonymized files
    if anonymized_only and not _file_is_anonymized(target_file):
        return {'error': 'This file has not been anonymized yet. Only anonymized files are accessible in this mode.'}

    file_hash = target_file.get('file_hash', '')
    actual_filename = target_file.get('original_filename', filename)

    # Step 2: Retrieve chunks via search_client (Strategy A), fall back to vector_store (B)
    raw_sections = []
    search_client = getattr(orchestrator, 'search_client', None)

    # Build filter for anonymized mode
    anon_filter = "is_anonymized eq 'true'" if anonymized_only else None

    if search_client:
        try:
            results = search_client.search(
                search_text="*",
                select=["id", "metadata", "content"],
                filter=anon_filter,
                top=1000
            )
            for r in results:
                meta_str = r.get("metadata", "{}")
                try:
                    meta = _json.loads(meta_str) if isinstance(meta_str, str) else meta_str
                except (ValueError, TypeError):
                    meta = {}
                if meta.get("file_hash") != file_hash:
                    continue
                section: Dict[str, Any] = {
                    "H1": meta.get("H1", ""),
                    "H2": meta.get("H2", ""),
                    "H3": meta.get("H3", ""),
                }
                if include_content_preview:
                    section["preview"] = (r.get("content", "") or "")[:150]
                raw_sections.append(section)
        except Exception:
            raw_sections = []  # fall through to Strategy B

    # Strategy B fallback: vector similarity search (respects anonymized mode)
    if not raw_sections:
        try:
            docs = _anon_search(
                f"structure contents sections headings {actual_filename}",
                k=30
            )
            for doc in docs:
                if doc.metadata.get('file_hash') != file_hash:
                    continue
                section = {
                    "H1": doc.metadata.get("H1", ""),
                    "H2": doc.metadata.get("H2", ""),
                    "H3": doc.metadata.get("H3", ""),
                }
                if include_content_preview:
                    section["preview"] = (doc.page_content or "")[:150]
                raw_sections.append(section)
        except Exception:
            pass

    # Step 3: Deduplicate and build outline
    seen: set = set()
    sections = []
    for s in raw_sections:
        key = (s.get("H1", ""), s.get("H2", ""), s.get("H3", ""))
        if key in seen or not any(key):
            continue
        seen.add(key)
        sections.append(s)

    has_structure = bool(sections)

    # Step 4: Build human-readable outline string
    outline_lines = []
    for s in sections:
        h1, h2, h3 = s.get("H1", ""), s.get("H2", ""), s.get("H3", "")
        if h1 and not h2 and not h3:
            outline_lines.append(f"# {h1}")
        elif h2 and not h3:
            outline_lines.append(f"  ## {h2}")
        elif h3:
            outline_lines.append(f"    ### {h3}")
    outline = "\n".join(outline_lines) if outline_lines else ""

    result: Dict[str, Any] = {
        "filename": actual_filename,
        "file_hash": file_hash,
        "has_structure": has_structure,
        "section_count": len(sections),
        "sections": sections,
        "outline": outline,
    }

    if not has_structure:
        result["message"] = (
            "No section headers found in chunk metadata. This document may have been indexed "
            "before SmartChunker was added, or it contains no Markdown-style headers. "
            "Consider reprocessing with process_name='chunking', target_version='v2_smart_headers'."
        )

    return result


@tool(args_schema=GetPrecomputedSummaryInput)
def get_precomputed_summary(file_hash: Optional[str] = None, filename: Optional[str] = None) -> Dict[str, Any]:
    """
    Retrieve the precomputed summary and extracted entities for a document.

    This is much faster than summarize_document because it reads cached metadata
    instead of re-querying chunks and calling the LLM. Use this when the user
    asks for a quick overview or "what is this document about?".

    Specify either file_hash or filename.
    """
    orchestrator = get_orchestrator()

    if not file_hash and not filename:
        return {'error': 'Must provide either file_hash or filename'}

    # Resolve to metadata dict
    all_files = orchestrator.list_files()
    target = None
    for f in all_files:
        if file_hash and f.get('file_hash') == file_hash:
            target = f
            break
        if filename and filename.lower() in f.get('original_filename', '').lower():
            target = f
            break

    if not target:
        return {'error': f'File not found: {filename or file_hash}'}

    anonymized_only = _is_anonymized_mode()

    # In anonymized mode, block un-anonymized files and strip sensitive data
    if anonymized_only and not _file_is_anonymized(target):
        return {'error': 'This file has not been anonymized yet. Only anonymized files are accessible in this mode.'}

    result = {
        'filename': target.get('original_filename', ''),
        'file_hash': target.get('file_hash', ''),
        'client_name': target.get('client_name', ''),
        'short_summary': target.get('short_summary', ''),
        'long_summary': target.get('long_summary', ''),
        'extracted_entities': target.get('extracted_entities', {}),
        'processing_versions': target.get('processing_versions', {}),
    }

    if anonymized_only:
        result = _strip_sensitive_metadata(result)

    return result


@tool(args_schema=RunGraphQueryInput)
def run_graph_query(gremlin_query: str) -> Dict[str, Any]:
    """
    Execute a Gremlin traversal against the knowledge graph (Azure Cosmos DB).

    Use this tool for relationship-based questions such as:
    - "What clients do we have?" -> g.V().hasLabel('Client').valueMap(true)
    - "What documents belong to client X?" -> g.V('client_x').outE('HAS_DOCUMENT').inV().valueMap(true)
    - "What technologies does document Y use?" -> g.V('doc_hash').outE('USES_TECHNOLOGY').inV().valueMap(true)

    Returns raw graph query results as JSON.
    """
    import json as _json

    graph = _get_graph_repo()
    if not graph:
        return {'error': 'Graph database is not configured or not available in this mode.'}

    try:
        results = graph.run_gremlin_query(gremlin_query)
        # Convert results to JSON-safe format
        serialisable = _json.loads(_json.dumps(results, default=str))
        return {
            'query': gremlin_query,
            'results': serialisable,
            'count': len(results),
        }
    except Exception as e:
        return {
            'error': f'Graph query failed: {str(e)}',
            'query': gremlin_query,
        }


# =============================================================================
# C1: Graph-Powered Navigation Tools
# =============================================================================

def _extract_graph_value(value, default=''):
    """Unwrap a Cosmos DB Gremlin valueMap(true) property value.

    valueMap(true) returns vertex properties as single-element lists
    (e.g. {'filename': ['doc.docx']}), while 'id' may come back as either
    a plain value or a single-element list depending on the driver version.
    """
    if isinstance(value, list):
        return value[0] if value else default
    return value if value is not None else default


def _attach_document_view_urls(documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Flatten id/filename and attach view_url for Document vertices.

    Mutates and returns *documents* (serialised valueMap(true) results) so
    downstream consumers (LLM response + _extract_response source cards)
    see flat file_hash/filename/view_url fields, matching the shape
    search_documents produces.
    """
    orchestrator = get_orchestrator()
    anonymized_only = _is_anonymized_mode()

    for doc in documents:
        file_hash = _extract_graph_value(doc.get('id'))
        doc['file_hash'] = file_hash
        doc['filename'] = _extract_graph_value(doc.get('filename'))
        doc['view_url'] = None
        if file_hash and not anonymized_only:
            doc['view_url'] = orchestrator.get_document_view_url(file_hash)

    return documents


@tool(args_schema=ClientOverviewInput)
def get_client_overview(client_name: str) -> Dict[str, Any]:
    """Get all documents, projects, and technologies for a client via the knowledge graph.

    Use this when users ask about a specific client's history, projects, or technologies.
    Much faster and more complete than vector search for relationship questions.
    """
    import json as _json

    graph = _get_graph_repo()
    if not graph:
        return {"error": "Knowledge graph not available in this mode."}

    client_id = f"client_{client_name.lower().replace(' ', '_')}"
    pk = "Client"

    try:
        # Get documents for this client
        documents = graph.run_gremlin_query(
            f"g.V(['{pk}', '{client_id}']).outE('HAS_DOCUMENT').inV().valueMap(true)"
        )
        # Get projects for this client
        projects = graph.run_gremlin_query(
            f"g.V(['{pk}', '{client_id}']).outE('HAS_PROJECT').inV().valueMap(true)"
        )
        # Get technologies (via documents)
        technologies = graph.run_gremlin_query(
            f"g.V(['{pk}', '{client_id}']).outE('HAS_DOCUMENT').inV()"
            f".outE('USES_TECHNOLOGY').inV().dedup().valueMap(true)"
        )

        serialise = lambda data: _json.loads(_json.dumps(data, default=str))

        return {
            "client_name": client_name,
            "client_id": client_id,
            "documents": _attach_document_view_urls(serialise(documents)),
            "document_count": len(documents),
            "projects": serialise(projects),
            "project_count": len(projects),
            "technologies": serialise(technologies),
            "technology_count": len(technologies),
        }
    except Exception as e:
        return {"error": f"Graph query failed: {str(e)}", "client_name": client_name}


@tool(args_schema=FindSimilarProjectsInput)
def find_similar_projects(technology: str) -> Dict[str, Any]:
    """Find all projects and documents that use a specific technology.

    Use this when users ask to find past work with a specific technology,
    e.g. 'find projects using Dynamics 365' or 'what have we done with Salesforce?'.
    """
    import json as _json

    graph = _get_graph_repo()
    if not graph:
        return {"error": "Knowledge graph not available in this mode."}

    tech_id = f"tech_{technology.lower().replace(' ', '_')}"
    pk = "Technology"

    try:
        # Find documents that use this technology
        documents = graph.run_gremlin_query(
            f"g.V(['{pk}', '{tech_id}']).inE('USES_TECHNOLOGY').outV().valueMap(true)"
        )

        # For each document, also find its client
        doc_with_clients = []
        for doc in documents:
            doc_id = doc.get('id', [doc.get('id', '')])[0] if isinstance(doc.get('id'), list) else doc.get('id', '')
            try:
                clients = graph.run_gremlin_query(
                    f"g.V(['Document', '{doc_id}']).inE('HAS_DOCUMENT').outV().valueMap(true)"
                )
                doc_entry = _json.loads(_json.dumps(doc, default=str))
                doc_entry['clients'] = _json.loads(_json.dumps(clients, default=str))
                doc_with_clients.append(doc_entry)
            except Exception:
                doc_with_clients.append(_json.loads(_json.dumps(doc, default=str)))

        return {
            "technology": technology,
            "technology_id": tech_id,
            "documents": _attach_document_view_urls(doc_with_clients),
            "document_count": len(doc_with_clients),
        }
    except Exception as e:
        return {"error": f"Graph query failed: {str(e)}", "technology": technology}


# =============================================================================
# C4: Proactive Insights Tool
# =============================================================================

def _generate_insight_narrative(insights: Dict[str, Any], llm) -> str:
    """Generate a narrative summary of collection insights using the LLM."""
    prompt = f"""Analyze these document collection statistics and provide 3-5 actionable insights in 2-3 sentences each:

Total documents: {insights['total_documents']}
Unclassified documents (no client): {len(insights['unclassified'])}
Missing summaries: {len(insights['missing_summaries'])}
Client distribution: {insights['client_doc_counts']}
Technology distribution: {insights['technology_counts']}
Recent uploads: {len(insights['recent_uploads'])} in the last batch

Provide insights about:
1. Collection health (unclassified docs, missing summaries)
2. Client coverage (which clients have many/few docs)
3. Technology trends (most common technologies)
4. Recommendations for improving the collection"""

    response = llm.invoke(prompt)
    return response.content


@tool
def get_collection_insights() -> Dict[str, Any]:
    """Analyze the document collection for patterns, gaps, and trends.

    Surfaces: unclassified documents, technology trends, client coverage gaps,
    and missing summaries. Use when users ask 'what do we have?', 'give me an
    overview', 'what's missing?', or any collection-level analysis question.
    """
    orchestrator = get_orchestrator()
    anonymized_only = _is_anonymized_mode()
    all_files = orchestrator.list_files()

    # In anonymized mode, only show anonymized files
    if anonymized_only:
        all_files = [f for f in all_files if _file_is_anonymized(f)]

    insights: Dict[str, Any] = {
        "total_documents": len(all_files),
        "unclassified": [],
        "technology_counts": {},
        "client_doc_counts": {},
        "recent_uploads": [],
        "missing_summaries": [],
    }

    for f in all_files:
        client = f.get("client_name", "")
        if not client:
            insights["unclassified"].append(f.get("original_filename", "Unknown"))
        else:
            insights["client_doc_counts"][client] = insights["client_doc_counts"].get(client, 0) + 1

        # Count technologies from extracted entities
        entities = f.get("extracted_entities", {}) or {}
        techs = entities.get("technologies", []) if isinstance(entities, dict) else []
        if isinstance(techs, list):
            for tech in techs:
                insights["technology_counts"][tech] = insights["technology_counts"].get(tech, 0) + 1

        # Track missing summaries
        if not f.get("short_summary"):
            insights["missing_summaries"].append(f.get("original_filename", "Unknown"))

    # Sort files by upload timestamp for recent uploads
    sorted_files = sorted(all_files, key=lambda x: x.get("upload_timestamp", "") or "", reverse=True)
    insights["recent_uploads"] = [
        {"filename": f.get("original_filename", "Unknown"), "date": (f.get("upload_timestamp", "") or "")[:10]}
        for f in sorted_files[:5]
    ]

    # Generate narrative insights
    try:
        insights["narrative"] = _generate_insight_narrative(insights, orchestrator.llm)
    except Exception:
        insights["narrative"] = "Unable to generate narrative insights."

    return insights


# List of all tools for the agent
ALL_TOOLS = [
    search_documents,
    list_files,
    get_file_info,
    compare_documents,
    summarize_document,
    list_templates,
    generate_document,
    extract_sow_variables,
    parse_template_variables,    # parse free-text chat input into typed dict
    extract_document_structure,  # tool #9 — section outline from SmartChunker metadata
    get_precomputed_summary,
    run_graph_query,
    get_client_overview,
    find_similar_projects,
    get_collection_insights,
]

# =============================================================================
# Tool Groups for Dynamic Tool Selection
# =============================================================================

BASE_TOOLS = [search_documents, list_files, get_file_info, get_precomputed_summary]

TOOL_GROUPS = {
    "search":     BASE_TOOLS,
    "compare":    BASE_TOOLS + [compare_documents, summarize_document],
    "summary":    BASE_TOOLS + [summarize_document],
    "generate":   BASE_TOOLS + [list_templates, generate_document,
                                extract_sow_variables, parse_template_variables,
                                extract_document_structure],
    "graph":      BASE_TOOLS + [run_graph_query, get_client_overview,
                                find_similar_projects],
    "collection": BASE_TOOLS + [get_collection_insights],
    "full":       ALL_TOOLS,
}
