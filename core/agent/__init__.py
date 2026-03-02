"""Agent module for agentic RAG with multi-step reasoning"""

from .tools import (
    search_documents,
    list_files,
    get_file_info,
    compare_documents,
    summarize_document,
    BASE_TOOLS,
    TOOL_GROUPS,
)
from .agent_executor import RAGAgent, AgentStep
from .prompts import AGENT_SYSTEM_PROMPT, build_prompt
from .query_classifier import classify_query

__all__ = [
    'search_documents',
    'list_files',
    'get_file_info',
    'compare_documents',
    'summarize_document',
    'BASE_TOOLS',
    'TOOL_GROUPS',
    'RAGAgent',
    'AgentStep',
    'AGENT_SYSTEM_PROMPT',
    'build_prompt',
    'classify_query',
]
