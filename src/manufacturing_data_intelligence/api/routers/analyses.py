"""Read the figures of one Analysis. The core calculates them; nothing is worked out here.

The documented examples are taken from the built-in sample, so they are always real answers.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query

from manufacturing_data_intelligence.api.dependencies import RequestedSnapshot
from manufacturing_data_intelligence.api.documentation import (
    example_answer,
    example_error,
    example_value,
)
from manufacturing_data_intelligence.api.errors import STORAGE_UNAVAILABLE, ApiError
from manufacturing_data_intelligence.api.sample import SAMPLE_SNAPSHOT
from manufacturing_data_intelligence.api.schemas import (
    AuditSummary,
    InvalidRowsPage,
    MachineFigures,
    Metadata,
    Metrics,
    Parts,
    ProductFigures,
    ResultsReport,
    Summary,
)
from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.data_errors import DataErrorCode, InvalidRow
from manufacturing_data_intelligence.core.report import (
    audit_section,
    build_results_report,
    machines_section,
    metrics_section,
    parts_section,
    products_section,
    summary_section,
)

router = APIRouter(
    prefix="/api/v1",
    tags=["Analyses"],
    responses={
        **example_error(
            404,
            "Unknown Analysis, Machine or Product",
            "analysis_not_found",
            "There is no Analysis with the ID '3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63'",
        ),
        **example_error(
            422,
            "Invalid request",
            "invalid_request",
            "limit: Input should be greater than or equal to 1",
        ),
        **example_error(503, "Storage is unavailable", "storage_unavailable", STORAGE_UNAVAILABLE),
    },
)


@router.get(
    "/analyses/{analysis_id}",
    summary="Read the whole Results Report",
    response_model=ResultsReport,
    responses=example_answer(build_results_report(SAMPLE_SNAPSHOT)),
)
def read_report(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return build_results_report(snapshot)


@router.get(
    "/summary/{analysis_id}",
    summary="Read the metadata, metrics and parts together",
    response_model=Summary,
    responses=example_answer(summary_section(SAMPLE_SNAPSHOT)),
)
def read_summary(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return summary_section(snapshot)


@router.get(
    "/metadata/{analysis_id}",
    summary="Read where the figures come from",
    response_model=Metadata,
    responses=example_answer(SAMPLE_SNAPSHOT.metadata.to_dict()),
)
def read_metadata(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return snapshot.metadata.to_dict()


@router.get(
    "/metrics/{analysis_id}",
    summary="Read the metrics of the whole plant",
    response_model=Metrics,
    responses=example_answer(metrics_section(SAMPLE_SNAPSHOT)),
)
def read_metrics(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return metrics_section(snapshot)


@router.get(
    "/parts/{analysis_id}",
    summary="Read how many parts were good",
    response_model=Parts,
    responses=example_answer(parts_section(SAMPLE_SNAPSHOT)),
)
def read_parts(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return parts_section(snapshot)


@router.get(
    "/audit/summary/{analysis_id}",
    summary="Read how many records were valid",
    response_model=AuditSummary,
    responses=example_answer(audit_section(SAMPLE_SNAPSHOT)),
)
def read_audit_summary(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return audit_section(snapshot)


def _page_of_rows(rows: list[InvalidRow], limit: int, offset: int) -> dict[str, Any]:
    return {
        "total_rows": len(rows),
        "limit": limit,
        "offset": offset,
        "rows": [row.to_dict() for row in rows[offset : offset + limit]],
    }


@router.get(
    "/audit/invalid-rows/{analysis_id}",
    summary="List the Invalid Rows",
    response_model=InvalidRowsPage,
    responses=example_answer(_page_of_rows(SAMPLE_SNAPSHOT.invalid_rows, limit=2, offset=0)),
)
def read_invalid_rows(
    snapshot: RequestedSnapshot,
    error_code: Annotated[
        DataErrorCode | None, Query(description="Only rows with at least one error of this type")
    ] = None,
    limit: Annotated[
        int,
        Query(
            ge=1, le=500, description="The most rows to return", openapi_examples=example_value(2)
        ),
    ] = 50,
    offset: Annotated[int, Query(ge=0, description="How many rows to skip")] = 0,
) -> dict[str, Any]:
    return _page_of_rows(metrics.invalid_rows(snapshot, error_code), limit, offset)


@router.get(
    "/analyses/{analysis_id}/machines",
    summary="Read every Machine",
    response_model=dict[str, MachineFigures],
    responses=example_answer(machines_section(SAMPLE_SNAPSHOT)),
)
def read_machines(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return machines_section(snapshot)


# IDs come from uploaded files and may contain a slash. `:path` accepts the rest of the address,
# whether the slash is encoded or not, because servers decode `%2F` before routes are matched.
@router.get(
    "/analyses/{analysis_id}/machines/{machine_id:path}",
    summary="Read one Machine",
    response_model=MachineFigures,
    responses=example_answer(machines_section(SAMPLE_SNAPSHOT)["MC-001"]),
)
def read_machine(
    snapshot: RequestedSnapshot,
    machine_id: Annotated[str, Path(openapi_examples=example_value("MC-001"))],
) -> dict[str, Any]:
    machines = machines_section(snapshot)
    if machine_id not in machines:
        raise ApiError(404, "machine_not_found", f"This Analysis has no Machine '{machine_id}'")
    figures: dict[str, Any] = machines[machine_id]
    return figures


@router.get(
    "/analyses/{analysis_id}/products",
    summary="Read every Product",
    response_model=dict[str, ProductFigures],
    responses=example_answer(products_section(SAMPLE_SNAPSHOT)),
)
def read_products(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return products_section(snapshot)


@router.get(
    "/analyses/{analysis_id}/products/{product_id:path}",
    summary="Read one Product",
    response_model=ProductFigures,
    responses=example_answer(products_section(SAMPLE_SNAPSHOT)["PRD-001"]),
)
def read_product(
    snapshot: RequestedSnapshot,
    product_id: Annotated[str, Path(openapi_examples=example_value("PRD-001"))],
) -> dict[str, Any]:
    products = products_section(snapshot)
    if product_id not in products:
        raise ApiError(404, "product_not_found", f"This Analysis has no Product '{product_id}'")
    figures: dict[str, Any] = products[product_id]
    return figures
