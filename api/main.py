"""FastAPI application assembly.

Only wiring lives here: create the app, attach middleware, include routers.
Business logic stays in core/.
"""

import logging

from fastapi import FastAPI

from api.config import API_TITLE, API_VERSION, API_DEBUG
from api.middleware.cors import add_cors
from api.middleware.error_handler import add_error_handlers
from api.middleware.logging import RequestLoggingMiddleware
from api.routers import documents, health, query, templates

# Basic logging setup so the access-log middleware has a handler.
logging.basicConfig(
    level=logging.DEBUG if API_DEBUG else logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)

app = FastAPI(
    title=API_TITLE,
    version=API_VERSION,
    debug=API_DEBUG,
)

# --- Middleware (order matters: last added = outermost) ---
add_cors(app)
app.add_middleware(RequestLoggingMiddleware)
add_error_handlers(app)

# --- Routers ---
app.include_router(health.router)
app.include_router(documents.router)
app.include_router(query.router)
app.include_router(templates.router)
