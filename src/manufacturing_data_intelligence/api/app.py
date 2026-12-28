"""Puts the API together."""

from importlib.metadata import version

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from manufacturing_data_intelligence.api.documentation import add_documentation_page
from manufacturing_data_intelligence.api.errors import register_error_handlers
from manufacturing_data_intelligence.api.routers import analyses, health
from manufacturing_data_intelligence.api.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Without settings, as when uvicorn calls this, read the environment."""
    settings = settings or Settings()
    app = FastAPI(
        title="Manufacturing Data Intelligence",
        description="Turns raw production-line records into trustworthy production figures.",
        version=version("manufacturing-data-intelligence"),
        # Scalar replaces the built-in documentation pages.
        docs_url=None,
        redoc_url=None,
    )
    register_error_handlers(app)
    add_documentation_page(app)
    app.include_router(health.router)
    app.include_router(analyses.router)
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET"]
    )
    return app
