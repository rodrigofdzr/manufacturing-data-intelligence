"""The interactive documentation at `/docs`, and the examples it shows."""

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.models import Example
from fastapi.responses import HTMLResponse
from scalar_fastapi import AgentScalarConfig, get_scalar_api_reference

from manufacturing_data_intelligence.api.schemas import ErrorResponse

# Pinned, so that the page only changes when we change it.
SCALAR_SCRIPT = (
    "https://cdn.jsdelivr.net/npm/@scalar/api-reference@1.89.0/dist/browser/standalone.js"
)

type Responses = dict[int | str, dict[str, Any]]


def add_documentation_page(app: FastAPI) -> None:
    @app.get("/docs", include_in_schema=False)
    def read_documentation() -> HTMLResponse:
        return get_scalar_api_reference(
            openapi_url=app.openapi_url,
            title=app.title,
            scalar_js_url=SCALAR_SCRIPT,
            # An empty icon. The default one is loaded from FastAPI's website.
            scalar_favicon_url="data:,",
            # Leave out Scalar's extras: usage tracking, adverts for its hosting, and AI services.
            telemetry=False,
            show_developer_tools="never",
            agent=AgentScalarConfig(disabled=True),
            hide_open_in_ai_links=True,
        )


def example_value(value: object) -> dict[str, Example]:
    """Document an example value of a parameter, which also fills in the "try it" form."""
    return {"sample": Example(value=value)}


def example_answer(content: object, status: int = 200) -> Responses:
    return {status: _json_example(content)}


def example_error(status: int, description: str, code: str, message: str) -> Responses:
    example = _json_example({"code": code, "message": message})
    return {status: {"model": ErrorResponse, "description": description, **example}}


def _json_example(content: object) -> dict[str, Any]:
    return {"content": {"application/json": {"example": content}}}
