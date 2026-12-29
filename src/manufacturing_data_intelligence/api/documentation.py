"""The interactive documentation at `/docs`, and the examples it shows."""

from enum import StrEnum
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


class Section(StrEnum):
    """The groups of endpoints in the documentation, in the order in which it shows them."""

    SUMMARY = "Summary"
    DATA_QUALITY = "Data quality"
    MACHINES = "Machines"
    PRODUCTS = "Products"


SECTION_DESCRIPTIONS = {
    Section.SUMMARY: (
        "Start here. Upload a CSV or JSON file to get the ID of its Analysis, then read the "
        "figures of the whole plant. Every other section needs an ID too. To try the API "
        "without a file, use the ID `sample`."
    ),
    Section.DATA_QUALITY: (
        "How far the source file can be trusted: how many records were valid, and each Invalid "
        "Row with the reasons why it was left out of the figures."
    ),
    Section.MACHINES: "The figures of each Machine, and of the Products it made.",
    Section.PRODUCTS: "The figures of each Product, and of the Machines that made it.",
}

type Responses = dict[int | str, dict[str, Any]]


def describe_sections() -> list[dict[str, Any]]:
    """Describe the sections in the format of OpenAPI, which calls them tags."""
    return [{"name": section, "description": SECTION_DESCRIPTIONS[section]} for section in Section]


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
