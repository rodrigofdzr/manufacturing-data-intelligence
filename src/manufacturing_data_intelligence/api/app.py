"""Puts the API together, with its interactive documentation at `/docs`."""

from importlib.metadata import version
from typing import Any

from anyio import CapacityLimiter
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from scalar_fastapi import AgentScalarConfig, get_scalar_api_reference

from manufacturing_data_intelligence.api import analyses, uploads
from manufacturing_data_intelligence.api.errors import register_error_handlers
from manufacturing_data_intelligence.api.schemas import Health, describe_sections
from manufacturing_data_intelligence.api.settings import CurrentSettings, Settings
from manufacturing_data_intelligence.api.storage import (
    InMemorySnapshotStore,
    SnapshotStore,
    SqlSnapshotStore,
)

# A lookup of the largest possible Analysis briefly needs about 100 MB, and the server has 512.
MAX_LOOKUPS_AT_ONCE = 2

# Pinned, so that the page only changes when we change it.
SCALAR_SCRIPT = (
    "https://cdn.jsdelivr.net/npm/@scalar/api-reference@1.89.0/dist/browser/standalone.js"
)


class DocumentedApi(FastAPI):
    """Documents a list before one of its entries.

    FastAPI follows the order of the routes, but some longer addresses have to be matched before
    shorter ones. Addresses with the same number of parts stay in the order of the code.
    """

    def openapi(self) -> dict[str, Any]:
        document = super().openapi()
        paths = document["paths"].items()
        document["paths"] = dict(sorted(paths, key=lambda item: item[0].count("/")))
        return document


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
    # For the hosting platform and not for readers of the documentation, so it is left out there.
    app.add_api_route("/health", read_health, include_in_schema=False)
    app.include_router(uploads.router)
    app.include_router(analyses.router)
    uploads.refuse_large_requests(app)
    # Added last, so that it also covers the answers of everything above.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        # Browsers hide this header from the page unless it is named here.
        expose_headers=["Location"],
    )
    return app


# `async`, so that it still answers when every worker thread is busy.
async def read_health(settings: CurrentSettings) -> Health:
    """Let the hosting platform check that the API runs. `commit` is the version of the code."""
    return Health(status="ok", commit=settings.commit)


def _choose_store(settings: Settings) -> SnapshotStore:
    """Only prepare the store. Connecting to the database would wake it up at every start."""
    if settings.database_connection_string:
        return SqlSnapshotStore(settings.database_connection_string)
    return InMemorySnapshotStore()


def add_documentation_page(app: FastAPI) -> None:
    @app.get("/docs", include_in_schema=False)
    def read_documentation() -> HTMLResponse:
        return get_scalar_api_reference(
            openapi_url=app.openapi_url,
            title=app.title,
            scalar_js_url=SCALAR_SCRIPT,
            # An empty icon. The default one is loaded from FastAPI's website.
            scalar_favicon_url="data:,",
            # There are few enough endpoints to show them all in the sidebar.
            default_open_all_tags=True,
            # Each endpoint already shows the format of its answers.
            hide_models=True,
            # Leave out Scalar's extras: usage tracking and adverts.
            telemetry=False,
            show_developer_tools="never",
            agent=AgentScalarConfig(disabled=True),
            hide_open_in_ai_links=True,
        )
