"""What the routes need before they can answer."""

from typing import Annotated

from fastapi import Depends, Path

from manufacturing_data_intelligence.api.documentation import example_value
from manufacturing_data_intelligence.api.errors import ApiError
from manufacturing_data_intelligence.api.sample import SAMPLE_ID, SAMPLE_SNAPSHOT
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot


def find_snapshot(
    analysis_id: Annotated[
        str,
        Path(
            description="The ID of an Analysis. `sample` is always available.",
            openapi_examples=example_value(SAMPLE_ID),
        ),
    ],
) -> PlantSnapshot:
    """Look up an Analysis. Every read goes through here, so this is where storage will plug in."""
    if analysis_id == SAMPLE_ID:
        return SAMPLE_SNAPSHOT
    raise ApiError(404, "analysis_not_found", f"There is no Analysis with the ID '{analysis_id}'")


RequestedSnapshot = Annotated[PlantSnapshot, Depends(find_snapshot)]
