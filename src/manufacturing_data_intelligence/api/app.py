"""Puts the API together."""

from importlib.metadata import version

from anyio import CapacityLimiter
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from manufacturing_data_intelligence.api.documentation import (
    DocumentedApi,
    add_documentation_page,
    describe_sections,
)
from manufacturing_data_intelligence.api.errors import register_error_handlers
from manufacturing_data_intelligence.api.routers import analyses, health, uploads
from manufacturing_data_intelligence.api.settings import Settings
from manufacturing_data_intelligence.api.sql_storage import SqlSnapshotStore
from manufacturing_data_intelligence.api.storage import InMemorySnapshotStore, SnapshotStore
from manufacturing_data_intelligence.api.upload_limits import refuse_large_requests

# A lookup of the largest possible Analysis briefly needs about 100 MB, and the server has 512.
MAX_LOOKUPS_AT_ONCE = 2


def create_app(settings: Settings | None = None, store: SnapshotStore | None = None) -> FastAPI:
    """Build the app. Uvicorn passes nothing, so the settings then come from the environment."""
    settings = settings or Settings()
    app = DocumentedApi(
        title="Manufacturing Data Intelligence",
        description="Turns raw production-line records into trustworthy production figures.",
        version=version("manufacturing-data-intelligence"),
        openapi_tags=describe_sections(),
        # Scalar replaces the built-in documentation pages.
        docs_url=None,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.store = store or _choose_store(settings)
    app.state.lookup_threads = CapacityLimiter(MAX_LOOKUPS_AT_ONCE)
    register_error_handlers(app)
    add_documentation_page(app)
    app.include_router(health.router)
    app.include_router(uploads.router)
    app.include_router(analyses.router)
    refuse_large_requests(app)
    # Added last, so that it also covers the answers of everything above.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        # Browsers hide this header from the page unless it is named here.
        expose_headers=["Location"],
    )
    return app


def _choose_store(settings: Settings) -> SnapshotStore:
    """Only prepare the store. Connecting to the database would wake it up at every start."""
    if settings.database_connection_string:
        return SqlSnapshotStore(settings.database_connection_string)
    return InMemorySnapshotStore()
