"""FastAPI application assembly.

Only wiring lives here: create the app, attach middleware, include routers.
Business logic stays in core/.
"""

import logging
import os
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.config import API_TITLE, API_VERSION, API_DEBUG
from api.middleware.cors import add_cors
from api.middleware.error_handler import add_error_handlers
from api.middleware.logging import RequestLoggingMiddleware
from api.routers import admin, anonymization, documents, graph, health, ingestion, jobs, presentations, query, templates, reprocessing

# Basic logging setup so the access-log middleware has a handler.
logging.basicConfig(
    level=logging.DEBUG if API_DEBUG else logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)

# Create the main app that will serve the API
api_app = FastAPI(
    title=API_TITLE,
    version=API_VERSION,
    debug=API_DEBUG,
)

# --- Middleware (order matters: last added = outermost) ---
add_cors(api_app)
api_app.add_middleware(RequestLoggingMiddleware)
add_error_handlers(api_app)

# --- API Routers ---
# These are included in the api_app, which will be mounted under /api
api_app.include_router(health.router)
api_app.include_router(documents.router)
api_app.include_router(query.router)
api_app.include_router(templates.router)
api_app.include_router(reprocessing.router)
api_app.include_router(anonymization.router)
api_app.include_router(jobs.router)
api_app.include_router(graph.router)
api_app.include_router(presentations.router)
api_app.include_router(ingestion.router)
api_app.include_router(admin.router)


# --- Root Application ---
# This is the main application that the server will run.
# It will serve the frontend and mount the API app under /api.
app = FastAPI()

# Mount the API application at /api
app.mount("/api", api_app)


# --- Frontend (SPA) ---
static_files_dir = os.path.join(os.path.dirname(__file__), "..", "static")

if os.path.exists(static_files_dir):
    # Serve built assets (JS/CSS bundles) via StaticFiles for proper caching headers
    assets_dir = os.path.join(static_files_dir, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        """Serve static files or fall back to index.html for SPA routing."""
        file_path = os.path.join(static_files_dir, full_path)
        if full_path and os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(static_files_dir, "index.html"))

    logging.info(f"Serving frontend (SPA) from {static_files_dir}")
else:
    logging.warning("Static files directory not found. Frontend will not be served.")
