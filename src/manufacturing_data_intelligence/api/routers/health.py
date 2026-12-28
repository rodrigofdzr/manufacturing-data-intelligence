"""Lets the hosting platform check that the API is running."""

from fastapi import APIRouter

from manufacturing_data_intelligence.api.schemas import Health

router = APIRouter(tags=["Health"])


# `async`, so that it still answers when every worker thread is busy.
@router.get("/health", summary="Check that the API is running")
async def read_health() -> Health:
    return Health(status="ok")
