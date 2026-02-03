"""FastAPI application assembly.

Only wiring lives here: create the app, attach middleware, include routers.
Business logic stays in core/.
"""

import logging
import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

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

# --- API Routers ---
# Note: We mount the API routers under "/api" to avoid conflicts with the frontend
app.include_router(health.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(query.router, prefix="/api")
app.include_router(templates.router, prefix="/api")


# --- Static Files (Frontend) ---
# This must be defined after all other routes
static_files_dir = os.path.join(os.path.dirname(__file__), "..", "static")

if os.path.exists(static_files_dir):
    app.mount("/", StaticFiles(directory=static_files_dir, html=True), name="static")
    logging.info(f"Serving static files from {static_files_dir}")
else:
    logging.warning("Static files directory not found. Frontend will not be served.")
