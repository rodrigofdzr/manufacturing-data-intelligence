"""What the routes need before they can answer."""

from typing import Annotated

from anyio import CapacityLimiter, to_thread
from fastapi import Depends, Path, Request

from manufacturing_data_intelligence.api.documentation import example_value
from manufacturing_data_intelligence.api.errors import ApiError
from manufacturing_data_intelligence.api.sample import SAMPLE_ID, SAMPLE_SNAPSHOT
from manufacturing_data_intelligence.api.settings import Settings
from manufacturing_data_intelligence.api.storage import SnapshotStore
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot


# `async`, so that `/health` doesn't need a worker thread.
async def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


CurrentSettings = Annotated[Settings, Depends(get_settings)]


def get_store(request: Request) -> SnapshotStore:
    """Return the one store that `create_app` was given. All requests share it."""
    store: SnapshotStore = request.app.state.store
    return store


Store = Annotated[SnapshotStore, Depends(get_store)]


def get_lookup_threads(request: Request) -> CapacityLimiter:
    threads: CapacityLimiter = request.app.state.lookup_threads
    return threads


async def find_snapshot(
    store: Store,
    lookup_threads: Annotated[CapacityLimiter, Depends(get_lookup_threads)],
    analysis_id: Annotated[
        str,
        Path(
            description="The ID of an Analysis. `sample` is always available.",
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
        message = f"There is no Analysis with the ID '{analysis_id}'"
        raise ApiError(404, "analysis_not_found", message)
    return snapshot


RequestedSnapshot = Annotated[PlantSnapshot, Depends(find_snapshot)]
