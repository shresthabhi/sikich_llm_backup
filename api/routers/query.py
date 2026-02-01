"""Query / RAG endpoints."""

from fastapi import APIRouter, HTTPException

from api.dependencies import get_orchestrator
from api.schemas.query import QueryRequest, QueryResult
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/api/query", tags=["query"])


@router.post("", response_model=APIResponse)
def query(body: QueryRequest):
    """Simple RAG query: similarity search + LLM answer generation."""
    orch = get_orchestrator()
    answer, sources = orch.ask(body.question)
    return APIResponse.ok(QueryResult(answer=answer, sources=sources).model_dump())


@router.post("/agent", response_model=APIResponse)
def query_agent(body: QueryRequest):
    """Agent-based multi-step RAG query (LangGraph agent with tool use)."""
    orch = get_orchestrator()
    answer, sources = orch.ask_agent(
        body.question,
        chat_history=body.chat_history,
    )
    return APIResponse.ok(QueryResult(answer=answer, sources=sources).model_dump())
