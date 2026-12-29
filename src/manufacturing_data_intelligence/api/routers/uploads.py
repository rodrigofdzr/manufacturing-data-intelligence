"""Create an Analysis from an uploaded file, and list the ones there are."""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import Response

from manufacturing_data_intelligence.api.dependencies import CurrentSettings, SavedAnalyses, Store
from manufacturing_data_intelligence.api.documentation import (
    Section,
    example_answer,
    example_error,
)
from manufacturing_data_intelligence.api.errors import (
    FILE_TOO_LARGE,
    MISSING_FILE,
    STORAGE_UNAVAILABLE,
    ApiError,
)
from manufacturing_data_intelligence.api.sample import SAMPLE_ID, SAMPLE_SNAPSHOT
from manufacturing_data_intelligence.api.schemas import CreatedAnalysis, Metadata
from manufacturing_data_intelligence.api.storage import keep_analysis
from manufacturing_data_intelligence.api.upload_limits import MAX_FILE_BYTES, MAX_REQUEST_BYTES
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.report import build_results_report

LONGEST_FILE_NAME = 255

router = APIRouter(tags=[Section.SUMMARY])


async def analysis_turn() -> AsyncIterator[None]:
    """Mark the time one upload spends on its analysis, so that FastAPI can limit how many run.

    One analysis can take most of the server's memory, so two at once could stop it.

    A turn includes saving, even though that can take a minute while the database wakes up. The
    figures stay in memory until they are saved, so letting others start would fill it up. Those
    others couldn't save anything before the database is awake either.
    """
    yield


# Not `async`: FastAPI then runs it in a worker thread, so other requests don't have to wait.
@router.post(
    "/api/v1/analyses",
    summary="Upload a file",
    description="Analyze a CSV or JSON file, and get the ID of its Analysis with all its figures.",
    status_code=201,
    response_model=CreatedAnalysis,
    max_body_size=MAX_REQUEST_BYTES,
    # With "function", a turn ends before the answer is sent. Otherwise, somebody with a slow
    # connection would keep everybody else waiting.
    dependencies=[Depends(analysis_turn, scope="function", max_concurrency=1)],
    responses={
        **example_answer(
            {
                "analysis_id": "3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63",
                "snapshot": SAMPLE_SNAPSHOT.to_dict(),
                "report": build_results_report(SAMPLE_SNAPSHOT),
            },
            status=201,
        ),
        **example_error(413, "File over 10 MB", "content_too_large", FILE_TOO_LARGE),
        **example_error(
            415,
            "Not a CSV or JSON file",
            "unsupported_file_type",
            "Unsupported file type. Use a .csv or .json file.",
        ),
        **example_error(
            422,
            "Unusable File, a file over one of the limits, or no file at all",
            "unusable_file",
            "Missing required columns: Cycle Time, Temperature.",
        ),
        **example_error(503, "Storage is unavailable", "storage_unavailable", STORAGE_UNAVAILABLE),
    },
)
def create_analysis(
    request: Request,
    file: Annotated[UploadFile, File(description="A CSV or JSON file of at most 10 MB")],
    store: Store,
    settings: CurrentSettings,
) -> Response:
    if (file.size or 0) > MAX_FILE_BYTES:
        raise ApiError(413, "content_too_large", FILE_TOO_LARGE)
    file_name = _clean_file_name(file.filename or "")
    if not file_name:
        raise ApiError(422, "invalid_request", MISSING_FILE)
    now = datetime.now(UTC).replace(microsecond=0)
    snapshot = analyze_file(
        file.file,
        file_name,
        generated_at=now,
        max_field_errors=settings.max_field_errors,
        max_pairs=settings.max_pairs,
    )
    analysis_id = str(keep_analysis(store, snapshot, now))
    location = request.app.url_path_for("read_report", analysis_id=analysis_id)
    # The report comes along, so that nobody has to look up what was just worked out.
    answer = {
        "analysis_id": analysis_id,
        "snapshot": snapshot.to_dict(),
        "report": build_results_report(snapshot),
    }
    # A finished response, because FastAPI would turn a dict into JSON outside the worker thread.
    # `json.dumps` writes special characters as codes such as `\u00e9`. Without that, one emoji
    # would make Python use four times the memory for the whole text.
    return Response(
        json.dumps(answer),
        status_code=201,
        headers={"Location": location},
        media_type="application/json",
    )


@router.get(
    "/api/v1/analyses",
    summary="All Analyses",
    description="The ID of every Analysis, with its source file. The newest comes after `sample`.",
    response_model=dict[str, Metadata],
    responses={
        **example_answer({SAMPLE_ID: SAMPLE_SNAPSHOT.metadata.to_dict()}),
        **example_error(503, "Storage is unavailable", "storage_unavailable", STORAGE_UNAVAILABLE),
    },
)
def read_analyses(saved: SavedAnalyses) -> dict[str, Any]:
    return {
        SAMPLE_ID: SAMPLE_SNAPSHOT.metadata.to_dict(),
        **{str(analysis_id): metadata.to_dict() for analysis_id, metadata in saved.items()},
    }


def _clean_file_name(sent_name: str) -> str:
    """Make the name safe to show. It is only a label and never says where to store something."""
    # Some browsers send the whole path. Windows separates folders with a backslash.
    name = sent_name.replace("\\", "/").split("/")[-1]
    # Line breaks and invisible characters could make a name look like something else.
    name = "".join(character for character in name if character.isprintable()).strip()
    # Keep the end, because it says what type of file it is.
    return name[-LONGEST_FILE_NAME:]
