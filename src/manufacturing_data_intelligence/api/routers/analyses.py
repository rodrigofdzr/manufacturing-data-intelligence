"""Read the figures of one Analysis. The core calculates them; nothing is worked out here."""

from typing import Annotated, Any

from fastapi import APIRouter, Query

from manufacturing_data_intelligence.api.dependencies import RequestedSnapshot
from manufacturing_data_intelligence.api.errors import ApiError
from manufacturing_data_intelligence.api.schemas import (
    DataQuality,
    InvalidRowsPage,
    MachineFigures,
    Metadata,
    ProductFigures,
    ResultsReport,
)
from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.data_errors import DataErrorCode
from manufacturing_data_intelligence.core.report import (
    build_results_report,
    data_quality_section,
    machines_section,
    products_section,
)

router = APIRouter(prefix="/api/v1/analyses/{analysis_id}", tags=["Analyses"])


@router.get("/metadata", summary="Read where the figures come from", response_model=Metadata)
def read_metadata(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return snapshot.metadata.to_dict()


@router.get(
    "/metrics/summary", summary="Read the whole Results Report", response_model=ResultsReport
)
def read_summary(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return build_results_report(snapshot)


@router.get("/audit", summary="Read how many records were valid", response_model=DataQuality)
def read_audit(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return data_quality_section(snapshot)


@router.get("/audit/invalid-rows", summary="List the Invalid Rows", response_model=InvalidRowsPage)
def read_invalid_rows(
    snapshot: RequestedSnapshot,
    error_code: Annotated[
        DataErrorCode | None, Query(description="Only rows with at least one error of this type")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=500, description="The most rows to return")] = 50,
    offset: Annotated[int, Query(ge=0, description="How many rows to skip")] = 0,
) -> dict[str, Any]:
    rows = metrics.invalid_rows(snapshot, error_code)
    return {
        "total_rows": len(rows),
        "limit": limit,
        "offset": offset,
        "rows": [row.to_dict() for row in rows[offset : offset + limit]],
    }


@router.get("/machines", summary="Read every Machine", response_model=dict[str, MachineFigures])
def read_machines(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return machines_section(snapshot)


# IDs come from uploaded files and may contain a slash. `:path` accepts the rest of the address,
# whether the slash is encoded or not, because servers decode `%2F` before routes are matched.
@router.get(
    "/machines/{machine_id:path}", summary="Read one Machine", response_model=MachineFigures
)
def read_machine(snapshot: RequestedSnapshot, machine_id: str) -> dict[str, Any]:
    machines = machines_section(snapshot)
    if machine_id not in machines:
        raise ApiError(404, "machine_not_found", f"This Analysis has no Machine '{machine_id}'")
    figures: dict[str, Any] = machines[machine_id]
    return figures


@router.get("/products", summary="Read every Product", response_model=dict[str, ProductFigures])
def read_products(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return products_section(snapshot)


@router.get(
    "/products/{product_id:path}", summary="Read one Product", response_model=ProductFigures
)
def read_product(snapshot: RequestedSnapshot, product_id: str) -> dict[str, Any]:
    products = products_section(snapshot)
    if product_id not in products:
        raise ApiError(404, "product_not_found", f"This Analysis has no Product '{product_id}'")
    figures: dict[str, Any] = products[product_id]
    return figures
