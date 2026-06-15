"""Query / RAG endpoints.

Streaming endpoints use ``async def`` generators so each yield posts straight to
the event loop instead of bouncing off the threadpool per token. The sync
producer (``QueryService.ask_stream`` / ``ask_agent_stream``) is consumed via
``starlette.concurrency.iterate_in_threadpool`` which wraps a sync iterable in
an async-friendly form without bouncing per element.

A short ``: ready\\n\\n`` SSE comment prelude is emitted before the first
producer call so the browser sees the connection open immediately, and a
periodic ``: keepalive`` comment fires while the agent is busy with tool calls
so reverse proxies (Nginx, Azure App Gateway) don't close idle streams.
"""

import asyncio
import json
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from starlette.concurrency import iterate_in_threadpool

from api.dependencies import get_orchestrator
from api.schemas.query import QueryRequest, QueryResult
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/query", tags=["query"])


@router.post("", response_model=APIResponse)
def query(body: QueryRequest):
    """Simple RAG query: similarity search + LLM answer generation."""
    orch = get_orchestrator()
    answer, sources, cited_indices = orch.query_service.ask(
        body.question, anonymized_only=body.anonymized
    )
    return APIResponse.ok(
        QueryResult(
            answer=answer,
            sources=sources,
            cited_indices=cited_indices,
        ).model_dump()
    )


@router.post("/agent", response_model=APIResponse)
def query_agent(body: QueryRequest):
    """Agent-based multi-step RAG query (LangGraph agent with tool use)."""
    orch = get_orchestrator()
    answer, sources, cited_indices = orch.query_service.ask_agent(
        body.question,
        chat_history=body.chat_history,
        anonymized_only=body.anonymized,
    )
    return APIResponse.ok(
        QueryResult(
            answer=answer,
            sources=sources,
            cited_indices=cited_indices,
        ).model_dump()
    )


# Headers tuned for low-latency SSE:
#   - no caching, no proxy buffering (X-Accel-Buffering for Nginx),
#   - identity content-encoding to disable any reverse-proxy gzip that would
#     wait for a buffer to fill before flushing.
_SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
    "Content-Encoding": "identity",
}


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, separators=(',', ':'))}\n\n"


# How long to wait (seconds) before sending a keepalive comment when the producer
# is idle (e.g. agent running a slow tool call). 15s comfortably beats default
# proxy idle timeouts (Nginx default is 60s, Azure App Gateway default is 30s).
_KEEPALIVE_INTERVAL_S = 15.0


async def _iterate_with_keepalive(sync_iter, interval: float = _KEEPALIVE_INTERVAL_S):
    """Yield items from a sync iterable; emit ``: keepalive`` SSE comments while
    the producer is idle longer than ``interval`` seconds.

    The producer runs in a threadpool worker via ``iterate_in_threadpool``; we
    race it against ``asyncio.sleep`` so we never block the event loop while
    waiting for the next item. When the producer wins, we forward its item.
    When the sleep wins, we emit a single keepalive comment and reset the race.
    """
    producer = iterate_in_threadpool(sync_iter)
    pending: asyncio.Task | None = None
    try:
        while True:
            if pending is None:
                pending = asyncio.ensure_future(producer.__anext__())
            try:
                item = await asyncio.wait_for(asyncio.shield(pending), timeout=interval)
                pending = None
                yield ("item", item)
            except asyncio.TimeoutError:
                yield ("keepalive", None)
                # Loop back; ``pending`` still holds the in-flight __anext__.
                continue
            except StopAsyncIteration:
                pending = None
                return
    finally:
        if pending is not None and not pending.done():
            pending.cancel()


@router.post("/stream")
async def query_stream(body: QueryRequest):
    """Streaming simple RAG query via SSE (async generator, threadpool producer)."""
    orch = get_orchestrator()

    async def event_generator():
        # Open the stream immediately so the browser commits to the connection
        # before the LLM has produced anything; without this the first byte can
        # be delayed by hundreds of ms.
        yield ": ready\n\n"
        try:
            sync_iter = orch.query_service.ask_stream(
                body.question, anonymized_only=body.anonymized
            )
            async for kind, item in _iterate_with_keepalive(sync_iter):
                if kind == "keepalive":
                    yield ": keepalive\n\n"
                    continue
                token, sources, cited_indices = item
                if token is not None:
                    yield _sse({"token": token})
                if sources is not None:
                    yield _sse({"sources": sources})
                if cited_indices is not None:
                    yield _sse({"cited_indices": cited_indices})
        except Exception as e:
            yield _sse({"error": str(e)})
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


@router.post("/agent/stream")
async def query_agent_stream(body: QueryRequest):
    """Streaming agent RAG query via SSE with real-time step events."""
    orch = get_orchestrator()
    trace_level = getattr(orch.settings, "agent_trace_level", "full")

    async def event_generator():
        yield ": ready\n\n"
        try:
            sync_iter = orch.query_service.ask_agent_stream(
                body.question,
                chat_history=body.chat_history,
                trace_level=trace_level,
                anonymized_only=body.anonymized,
            )
            async for kind, item in _iterate_with_keepalive(sync_iter):
                if kind == "keepalive":
                    yield ": keepalive\n\n"
                    continue
                token, sources, step, answer_patch, cited_indices = item
                if step is not None:
                    yield _sse({"step": step.to_dict(trace_level)})
                if token is not None:
                    yield _sse({"token": token})
                if sources is not None:
                    yield _sse({"sources": sources})
                if answer_patch is not None:
                    yield _sse({"answer_patch": answer_patch})
                if cited_indices is not None:
                    yield _sse({"cited_indices": cited_indices})
        except Exception as e:
            yield _sse({"error": str(e)})
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )
