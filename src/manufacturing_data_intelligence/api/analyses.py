"""Find an Analysis and read its figures. The core calculates them; nothing is worked out here.

The documented examples are taken from the built-in sample, so they are always real answers.
"""

import json
import pathlib
from typing import Annotated, Any, Final, Literal
from uuid import UUID

from anyio import CapacityLimiter, to_thread
from fastapi import APIRouter, Depends, Path, Query, Request
from pydantic import ValidationError, ValidatorFunctionWrapHandler, WrapValidator
from pydantic_core import PydanticCustomError
from starlette.convertors import PathConvertor, register_url_convertor

from manufacturing_data_intelligence.api.errors import (
    analysis_not_found,
    example_error,
    invalid_request,
    machine_not_found,
    product_not_found,
    product_not_on_machine,
    storage_unavailable,
)
from manufacturing_data_intelligence.api.schemas import (
    AuditSummary,
    InvalidRowsPage,
    MachineFigures,
    MachineTotals,
    Metadata,
    OutputCounts,
    Parts,
    ProductFigures,
    ProductionShare,
    ProductOnMachine,
    ResultsReport,
    Section,
    Summary,
    example_answer,
    example_value,
)
from manufacturing_data_intelligence.api.storage import SnapshotStore
from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.report import (
    audit_section,
    build_results_report,
    machine_totals_section,
    machines_section,
    parts_section,
    product_on_machine_section,
    product_totals_section,
    products_section,
    summary_section,
)
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot
from manufacturing_data_intelligence.core.validation import DataErrorCode, InvalidRow

# The built-in sample Analysis works without a file or a database.
SAMPLE_ID: Final = "sample"
# The project's own saved results, so that the API and the published files show the same sample.
SAMPLE_FILE = pathlib.Path(__file__).parents[3] / "output" / "snapshot.json"

# Loaded once at startup, so a missing file is noticed there and not on a request.
SAMPLE_SNAPSHOT = PlantSnapshot.from_dict(json.loads(SAMPLE_FILE.read_text(encoding="utf-8")))


def get_store(request: Request) -> SnapshotStore:
    """Return the one store that `create_app` was given. All requests share it."""
    store: SnapshotStore = request.app.state.store
    return store


Store = Annotated[SnapshotStore, Depends(get_store)]


def get_lookup_threads(request: Request) -> CapacityLimiter:
    threads: CapacityLimiter = request.app.state.lookup_threads
    return threads


def _explain_malformed_id(value: Any, validate: ValidatorFunctionWrapHandler) -> Any:
    """Give one reason. Pydantic would give one for not being `sample` and one for not a UUID."""
    try:
        return validate(value)
    except ValidationError:
        raise PydanticCustomError("analysis_id", "Must be a UUID or 'sample'") from None


# Any version of UUID, because IDs were not always made as version 4.
AnalysisId = Annotated[Literal["sample"] | UUID, WrapValidator(_explain_malformed_id)]


LookupThreads = Annotated[CapacityLimiter, Depends(get_lookup_threads)]


async def find_snapshot(
    store: Store,
    lookup_threads: LookupThreads,
    analysis_id: Annotated[
        AnalysisId,
        Path(
            description="The UUID of an Analysis. `sample` is always available.",
            openapi_examples=example_value(SAMPLE_ID),
        ),
    ],
) -> PlantSnapshot:
    """Look up an Analysis. The sample comes first, so it works even when storage doesn't.

    A lookup can take a minute while the database wakes up. Lookups therefore have a few threads of
    their own. Otherwise they could use all the threads that the sample and `/docs` need as well.
    """
    if analysis_id == SAMPLE_ID:
        return SAMPLE_SNAPSHOT
    snapshot = await to_thread.run_sync(store.find, analysis_id, limiter=lookup_threads)
    if snapshot is None:
        raise analysis_not_found(analysis_id)
    return snapshot


RequestedSnapshot = Annotated[PlantSnapshot, Depends(find_snapshot)]


async def list_analyses(store: Store, lookup_threads: LookupThreads) -> dict[UUID, BatchMetadata]:
    """List the saved Analyses. This can take as long as a lookup, so it uses the same threads."""
    return await to_thread.run_sync(store.list_all, limiter=lookup_threads)


SavedAnalyses = Annotated[dict[UUID, BatchMetadata], Depends(list_analyses)]


router = APIRouter(
    prefix="/api/v1",
    responses={
        **example_error(
            "Unknown Analysis, Machine or Product",
            analysis_not_found("3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63"),
        ),
        **example_error(
            "Invalid request",
            invalid_request("limit: Input should be greater than or equal to 1"),
        ),
        **example_error("Storage is unavailable", storage_unavailable()),
    },
)


@router.get(
    "/analyses/{analysis_id}",
    tags=[Section.SUMMARY],
    summary="Whole Results Report",
    description="Every figure at once, with the breakdowns by Machine and by Product.",
    response_model=ResultsReport,
    responses=example_answer(build_results_report(SAMPLE_SNAPSHOT)),
)
def read_report(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return build_results_report(snapshot)


@router.get(
    "/summary/{analysis_id}",
    tags=[Section.SUMMARY],
    summary="Summary",
    description="The metadata, metrics and parts together, without any breakdowns.",
    response_model=Summary,
    responses=example_answer(summary_section(SAMPLE_SNAPSHOT)),
)
def read_summary(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return summary_section(snapshot)


@router.get(
    "/metadata/{analysis_id}",
    tags=[Section.SUMMARY],
    summary="Metadata",
    description="The source file's name, when it was analyzed and the version of the format.",
    response_model=Metadata,
    responses=example_answer(SAMPLE_SNAPSHOT.metadata.to_dict()),
)
def read_metadata(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return snapshot.metadata.to_dict()


@router.get(
    "/parts/{analysis_id}",
    tags=[Section.SUMMARY],
    summary="Parts",
    description="How many parts were made, and how many were good or defective.",
    response_model=Parts,
    responses=example_answer(parts_section(SAMPLE_SNAPSHOT)),
)
def read_parts(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return parts_section(snapshot)


@router.get(
    "/audit/summary/{analysis_id}",
    tags=[Section.DATA_QUALITY],
    summary="Audit summary",
    description="How many records were valid, the Error Rate and the errors by type.",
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
    tags=[Section.DATA_QUALITY],
    summary="Invalid Rows",
    description="Each Invalid Row with all its errors, in pages.",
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


MachineId = Annotated[str, Path(openapi_examples=example_value("MC-001"))]
ProductId = Annotated[str, Path(openapi_examples=example_value("PRD-001"))]


class _ShortestPath(PathConvertor):
    """Like `:path`, but stops at the first place where the rest of the address fits."""

    regex = ".*?"


register_url_convertor("shortest_path", _ShortestPath())


def _check_machine(snapshot: PlantSnapshot, machine_id: str) -> None:
    if machine_id not in snapshot.machines:
        raise machine_not_found(machine_id)


def _machine_figures(snapshot: PlantSnapshot, machine_id: str) -> dict[str, Any]:
    _check_machine(snapshot, machine_id)
    figures: dict[str, Any] = machines_section(snapshot)[machine_id]
    return figures


def _product_figures(snapshot: PlantSnapshot, product_id: str) -> dict[str, Any]:
    products = products_section(snapshot)
    if product_id not in products:
        raise product_not_found(product_id)
    figures: dict[str, Any] = products[product_id]
    return figures


@router.get(
    "/machines/{analysis_id}",
    tags=[Section.MACHINES],
    summary="All Machines",
    description="The totals of every Machine, without its Products.",
    response_model=dict[str, MachineTotals],
    responses=example_answer(machine_totals_section(SAMPLE_SNAPSHOT)),
)
def read_machines(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return machine_totals_section(snapshot)


# IDs come from uploaded files and may contain a slash. `:path` accepts the rest of the address,
# whether the slash is encoded or not, because servers decode `%2F` before routes are matched.
# So the longer addresses must come first, or their ends would be read as part of the ID.
# The Machine ends at the first `/products/`, so that every Product ID works here.
@router.get(
    "/machines/{analysis_id}/{machine_id:shortest_path}/products/{product_id:path}",
    tags=[Section.MACHINES],
    summary="One Product on a Machine",
    description="One Product on one Machine. The share is of the Machine's Good Parts.",
    response_model=ProductOnMachine,
    responses=example_answer(product_on_machine_section(SAMPLE_SNAPSHOT, "MC-001", "PRD-001")),
)
def read_product_on_machine(
    snapshot: RequestedSnapshot, machine_id: MachineId, product_id: ProductId
) -> dict[str, Any]:
    _check_machine(snapshot, machine_id)
    if product_id not in snapshot.machines[machine_id].outputs_by_product:
        raise product_not_on_machine(machine_id, product_id)
    return product_on_machine_section(snapshot, machine_id, product_id)


@router.get(
    "/machines/{analysis_id}/{machine_id:path}/products",
    tags=[Section.MACHINES],
    summary="Products of a Machine",
    description="Only the Products of one Machine, with their share of its Good Parts.",
    response_model=dict[str, ProductionShare],
    responses=example_answer(_machine_figures(SAMPLE_SNAPSHOT, "MC-001")["products"]),
)
def read_products_of_machine(snapshot: RequestedSnapshot, machine_id: MachineId) -> dict[str, Any]:
    products: dict[str, Any] = _machine_figures(snapshot, machine_id)["products"]
    return products


@router.get(
    "/machines/{analysis_id}/{machine_id:path}",
    tags=[Section.MACHINES],
    summary="One Machine",
    description="The totals of one Machine, with its Products.",
    response_model=MachineFigures,
    responses=example_answer(_machine_figures(SAMPLE_SNAPSHOT, "MC-001")),
)
def read_machine(snapshot: RequestedSnapshot, machine_id: MachineId) -> dict[str, Any]:
    return _machine_figures(snapshot, machine_id)


@router.get(
    "/products/{analysis_id}",
    tags=[Section.PRODUCTS],
    summary="All Products",
    description="The totals of every Product, without its Machines.",
    response_model=dict[str, OutputCounts],
    responses=example_answer(product_totals_section(SAMPLE_SNAPSHOT)),
)
def read_products(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return product_totals_section(snapshot)


@router.get(
    "/products/{analysis_id}/{product_id:path}/machines",
    tags=[Section.PRODUCTS],
    summary="Machines of a Product",
    description="Only the Machines of one Product, with their share of its Good Parts.",
    response_model=dict[str, ProductionShare],
    responses=example_answer(_product_figures(SAMPLE_SNAPSHOT, "PRD-001")["machines"]),
)
def read_machines_of_product(snapshot: RequestedSnapshot, product_id: ProductId) -> dict[str, Any]:
    machines: dict[str, Any] = _product_figures(snapshot, product_id)["machines"]
    return machines


@router.get(
    "/products/{analysis_id}/{product_id:path}",
    tags=[Section.PRODUCTS],
    summary="One Product",
    description="The totals of one Product, with its Machines.",
    response_model=ProductFigures,
    responses=example_answer(_product_figures(SAMPLE_SNAPSHOT, "PRD-001")),
)
def read_product(snapshot: RequestedSnapshot, product_id: ProductId) -> dict[str, Any]:
    return _product_figures(snapshot, product_id)
