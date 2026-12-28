"""Read the figures of one Analysis. The core calculates them; nothing is worked out here."""

from typing import Any

from fastapi import APIRouter

from manufacturing_data_intelligence.api.dependencies import RequestedSnapshot
from manufacturing_data_intelligence.api.schemas import Metadata, ResultsReport
from manufacturing_data_intelligence.core.report import build_results_report

router = APIRouter(prefix="/api/v1/analyses/{analysis_id}", tags=["Analyses"])


@router.get("/metadata", summary="Read where the figures come from", response_model=Metadata)
def read_metadata(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return snapshot.metadata.to_dict()


@router.get(
    "/metrics/summary", summary="Read the whole Results Report", response_model=ResultsReport
)
def read_summary(snapshot: RequestedSnapshot) -> dict[str, Any]:
    return build_results_report(snapshot)
