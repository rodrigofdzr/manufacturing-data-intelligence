"""Lets the hosting platform check that the API is running."""

from fastapi import APIRouter

from manufacturing_data_intelligence.api.dependencies import CurrentSettings
from manufacturing_data_intelligence.api.schemas import Health

# For the hosting platform and not for readers of the documentation, so it is left out there.
router = APIRouter(include_in_schema=False)


# `async`, so that it still answers when every worker thread is busy.
@router.get("/health")
async def read_health(settings: CurrentSettings) -> Health:
    """`commit` is the version of the code that answers."""
    return Health(status="ok", commit=settings.commit)
