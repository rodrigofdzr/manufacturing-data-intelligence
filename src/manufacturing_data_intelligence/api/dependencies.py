"""What the routes need before they can answer."""

from typing import Annotated

from fastapi import Depends, Path, Request

from manufacturing_data_intelligence.api.documentation import example_value
from manufacturing_data_intelligence.api.errors import ApiError
from manufacturing_data_intelligence.api.sample import SAMPLE_ID, SAMPLE_SNAPSHOT
from manufacturing_data_intelligence.api.settings import Settings
from manufacturing_data_intelligence.api.storage import SnapshotStore
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


CurrentSettings = Annotated[Settings, Depends(get_settings)]


def get_store(request: Request) -> SnapshotStore:
    """Return the one store that `create_app` was given. All requests share it."""
    store: SnapshotStore = request.app.state.store
    return store


Store = Annotated[SnapshotStore, Depends(get_store)]


def find_snapshot(
    store: Store,
    analysis_id: Annotated[
        str,
        Path(
            description="The ID of an Analysis. `sample` is always available.",
            openapi_examples=example_value(SAMPLE_ID),
        ),
    ],
) -> PlantSnapshot:
    """Look up an Analysis. The sample comes first, so it works even when storage doesn't."""
    if analysis_id == SAMPLE_ID:
        return SAMPLE_SNAPSHOT
    snapshot = store.find(analysis_id)
    if snapshot is None:
        message = f"There is no Analysis with the ID '{analysis_id}'"
        raise ApiError(404, "analysis_not_found", message)
    return snapshot


RequestedSnapshot = Annotated[PlantSnapshot, Depends(find_snapshot)]
