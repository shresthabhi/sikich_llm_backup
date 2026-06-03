"""Query / RAG endpoints."""

import json
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from api.dependencies import get_orchestrator
from api.schemas.query import QueryRequest, QueryResult
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/query", tags=["query"])


@router.post("", response_model=APIResponse)
def query(body: QueryRequest):
    """Simple RAG query: similarity search + LLM answer generation."""
    orch = get_orchestrator()
    answer, sources = orch.query_service.ask(body.question, anonymized_only=body.anonymized)
    return APIResponse.ok(QueryResult(answer=answer, sources=sources).model_dump())


@router.post("/agent", response_model=APIResponse)
def query_agent(body: QueryRequest):
    """Agent-based multi-step RAG query (LangGraph agent with tool use)."""
    orch = get_orchestrator()
    answer, sources = orch.query_service.ask_agent(
        body.question,
        chat_history=body.chat_history,
        anonymized_only=body.anonymized,
    )
    return APIResponse.ok(QueryResult(answer=answer, sources=sources).model_dump())


_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}


@router.post("/stream")
def query_stream(body: QueryRequest):
    """Streaming simple RAG query via SSE."""
    orch = get_orchestrator()

    def event_generator():
        try:
            for token, sources in orch.query_service.ask_stream(body.question, anonymized_only=body.anonymized):
                if token is not None:
                    yield f"data: {json.dumps({'token': token})}\n\n"
                if sources is not None:
                    yield f"data: {json.dumps({'sources': sources})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


@router.post("/agent/stream")
def query_agent_stream(body: QueryRequest):
    """Streaming agent RAG query via SSE with real-time step events."""
    orch = get_orchestrator()
    trace_level = getattr(orch.settings, "agent_trace_level", "full")

    def event_generator():
        try:
            for token, sources, step, answer_patch in orch.query_service.ask_agent_stream(
                body.question, chat_history=body.chat_history, trace_level=trace_level,
                anonymized_only=body.anonymized,
            ):
                if step is not None:
                    yield f"data: {json.dumps({'step': step.to_dict(trace_level)})}\n\n"
                if token is not None:
                    yield f"data: {json.dumps({'token': token})}\n\n"
                if sources is not None:
                    yield f"data: {json.dumps({'sources': sources})}\n\n"
                if answer_patch is not None:
                    # Final redacted answer — UI replaces streamed text with this
                    yield f"data: {json.dumps({'answer_patch': answer_patch})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )
