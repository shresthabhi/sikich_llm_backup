"""Request/response schemas for the query endpoints."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    """Body for POST /api/query and POST /api/query/agent."""

    question: str = Field(..., min_length=1)
    file_hashes: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    top_k: Optional[int] = Field(None, ge=1, le=20)
    chat_history: Optional[List[Dict[str, str]]] = None
    anonymized: bool = False


class SourceItem(BaseModel):
    filename: str = ""
    page: Any = None
    snippet: str = ""
    file_hash: str = ""
    view_url: Optional[str] = None


class QueryResult(BaseModel):
    answer: str
    sources: List[SourceItem] = []
