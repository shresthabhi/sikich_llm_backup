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
    k: int = Field(default=3, description="Number of results to return (1-10)", ge=1, le=10)
    file_filter: Optional[str] = Field(default=None, description="Optional filename filter to search within specific files")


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
# Tool Definitions
# =============================================================================

@tool(args_schema=SearchDocsInput)
def search_documents(query: str, k: int = 3, file_filter: Optional[str] = None) -> Dict[str, Any]:
    """
    Search through indexed documents using semantic similarity.

    Use this tool to find relevant information in the document collection.
    Returns the most relevant document chunks with their sources.
    """
    orchestrator = get_orchestrator()

    # Perform similarity search
    docs = orchestrator.vector_store.similarity_search(query, k=k)

    # Filter by filename if specified
    if file_filter:
        docs = [d for d in docs if file_filter.lower() in d.metadata.get('original_filename', '').lower()]

    # Format results
    results = []
    for doc in docs:
        file_hash = doc.metadata.get('file_hash', '')
        page = doc.metadata.get('page', None)
        view_url = orchestrator.get_document_view_url(file_hash, page=page) if file_hash else None

        results.append({
            'filename': doc.metadata.get('original_filename', 'Unknown'),
            'page': page if page is not None else 'N/A',
            'content': doc.page_content,
            'file_hash': file_hash,
            'view_url': view_url
        })

    return {
        'results': results,
        'count': len(results),
        'query': query
    }


@tool(args_schema=ListFilesInput)
def list_files(tags: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    List all available files in the document collection.

    Use this tool to see what documents are available for querying.
    Can filter by tags to find specific categories of documents.
    """
    orchestrator = get_orchestrator()

    files = orchestrator.list_files(tags=tags)

    # Format for display
    file_list = []
    for f in files:
        file_list.append({
            'filename': f.get('original_filename', 'Unknown'),
            'file_type': f.get('file_type', 'Unknown'),
            'size_kb': round(f.get('file_size', 0) / 1024, 2),
            'tags': f.get('tags', []),
            'upload_date': f.get('upload_timestamp', '')[:10] if f.get('upload_timestamp') else 'Unknown',
            'file_hash': f.get('file_hash', '')
        })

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

    # Generate view URL
    view_url = orchestrator.get_document_view_url(target_file.get('file_hash', ''))

    return {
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
        'view_url': view_url
    }


@tool(args_schema=CompareDocsInput)
def compare_documents(query: str, file_names: List[str]) -> Dict[str, Any]:
    """
    Compare information across multiple documents.

    Use this tool when you need to find and compare specific information
    across different documents. Useful for comparing reports, analyzing
    differences, or finding common themes.
    """
    orchestrator = get_orchestrator()

    # Search for relevant content in each specified file
    comparison_results = {}
    all_sources = []

    for filename in file_names:
        # Search within this specific file
        docs = orchestrator.vector_store.similarity_search(query, k=3)

        # Filter to only this file
        file_docs = [d for d in docs if filename.lower() in d.metadata.get('original_filename', '').lower()]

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

            # Add to sources
            for doc in file_docs:
                page = doc.metadata.get('page', None)
                view_url = orchestrator.get_document_view_url(file_hash, page=page) if file_hash else None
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

    return {
        'query': query,
        'files_compared': file_names,
        'comparison': comparison_results,
        'sources': all_sources
    }


@tool(args_schema=SummarizeDocInput)
def summarize_document(filename: str, summary_type: str = "brief") -> Dict[str, Any]:
    """
    Generate a summary of a specific document.

    Use this tool to get an overview of a document's contents.
    Summary types:
    - 'brief': 1-2 sentence overview
    - 'detailed': Full paragraph summary
    - 'bullets': Key points as bullet list
    """
    orchestrator = get_orchestrator()

    # Find the file
    all_files = orchestrator.list_files()
    target_file = None

    for f in all_files:
        if filename.lower() in f.get('original_filename', '').lower():
            target_file = f
            break

    if not target_file:
        return {'error': f'File not found: {filename}'}

    # Get all chunks for this file by searching with a broad query
    docs = orchestrator.vector_store.similarity_search(
        f"content from {target_file['original_filename']}",
        k=10
    )

    # Filter to only chunks from this file
    file_docs = [d for d in docs if d.metadata.get('file_hash') == target_file.get('file_hash')]

    if not file_docs:
        return {
            'error': 'No content found for this file',
            'filename': target_file.get('original_filename')
        }

    # Combine content for summarization
    combined_content = "\n\n".join([d.page_content for d in file_docs])

    # Create summary prompt based on type
    if summary_type == "brief":
        prompt = f"Provide a 1-2 sentence summary of the following document content:\n\n{combined_content[:3000]}"
    elif summary_type == "detailed":
        prompt = f"Provide a detailed paragraph summary of the following document content:\n\n{combined_content[:4000]}"
    else:  # bullets
        prompt = f"Provide a bullet-point summary of the key points in the following document content:\n\n{combined_content[:4000]}"

    # Generate summary using LLM
    response = orchestrator.llm.invoke(prompt)

    # Get view URL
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


# List of all tools for the agent
ALL_TOOLS = [
    search_documents,
    list_files,
    get_file_info,
    compare_documents,
    summarize_document,
    list_templates,      # NEW
    generate_document    # NEW
]
