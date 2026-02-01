"""API-specific configuration (CORS origins, debug flag, etc.)."""

import os


# CORS -------------------------------------------------------------------
# Comma-separated list in env, or permissive default for local dev.
_raw = os.getenv("API_CORS_ORIGINS", "*")
CORS_ORIGINS: list[str] = [o.strip() for o in _raw.split(",") if o.strip()]

# General ----------------------------------------------------------------
API_DEBUG: bool = os.getenv("API_DEBUG", "false").lower() in ("1", "true", "yes")
API_VERSION: str = "0.1.0"
API_TITLE: str = "Sikich Assistant API"
