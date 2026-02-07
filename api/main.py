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
from api.routers import documents, health, query, templates, reprocessing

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


# --- Root Application ---
# This is the main application that the server will run.
# It will serve the frontend and mount the API app under /api.
app = FastAPI()

# Mount the API application at /api
app.mount("/api", api_app)


# --- Static Files (Frontend) ---
# This must be defined after all other routes
static_files_dir = os.path.join(os.path.dirname(__file__), "..", "static")

if os.path.exists(static_files_dir):
    app.mount("/", StaticFiles(directory=static_files_dir, html=True), name="static")
    logging.info(f"Serving static files from {static_files_dir}")
else:
    logging.warning("Static files directory not found. Frontend will not be served.")
