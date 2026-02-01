"""Dependency injection helpers for FastAPI.

The orchestrator is heavy (Azure SDK clients, embeddings model, vector store)
so we create it once and re-use it across requests via FastAPI's dependency
injection system.
"""

from __future__ import annotations

import io
import threading
from functools import lru_cache
from typing import TYPE_CHECKING

from dotenv import load_dotenv

if TYPE_CHECKING:
    from core.orchestrator import EnhancedAzureRAGOrchestrator

# Ensure .env is loaded before any Settings() call.
load_dotenv()

_orchestrator_lock = threading.Lock()
_orchestrator_instance: "EnhancedAzureRAGOrchestrator | None" = None


def get_orchestrator() -> "EnhancedAzureRAGOrchestrator":
    """Return the singleton orchestrator (thread-safe lazy init)."""
    global _orchestrator_instance
    if _orchestrator_instance is None:
        with _orchestrator_lock:
            if _orchestrator_instance is None:
                from core.orchestrator import EnhancedAzureRAGOrchestrator
                _orchestrator_instance = EnhancedAzureRAGOrchestrator()
    return _orchestrator_instance


# ---- File adapter -------------------------------------------------------
# The core IngestService expects Streamlit-style UploadedFile objects with
# .name  (str) and .getvalue() -> bytes.  FastAPI gives us UploadFile which
# has .filename and async .read().  This thin wrapper bridges the gap so we
# never touch core business logic.

class UploadFileAdapter:
    """Adapts a raw filename + bytes to the interface expected by IngestService."""

    def __init__(self, filename: str, content: bytes):
        self.name = filename
        self._content = content

    def getvalue(self) -> bytes:
        return self._content

    def seek(self, pos: int) -> None:
        pass  # content is always the full bytes; seek is a no-op

    def read(self) -> bytes:
        return self._content
