"""Create an Analysis from an uploaded file, and list the ones there are."""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, File, Request, Response, UploadFile
from starlette.middleware.base import RequestResponseEndpoint

from manufacturing_data_intelligence.api.analyses import (
    SAMPLE_ID,
    SAMPLE_SNAPSHOT,
    SavedAnalyses,
    Store,
)
from manufacturing_data_intelligence.api.errors import (
    error_response,
    example_error,
    file_too_large,
    missing_file,
    refused_file,
    storage_unavailable,
)
from manufacturing_data_intelligence.api.schemas import (
    CreatedAnalysis,
    Metadata,
    Section,
    example_answer,
)
from manufacturing_data_intelligence.api.settings import CurrentSettings
from manufacturing_data_intelligence.api.storage import keep_analysis
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.readers import UnsupportedFileTypeError, UnusableFileError
from manufacturing_data_intelligence.core.report import build_results_report

MAX_FILE_BYTES = 10 * 1024 * 1024
# A request also holds the file's name and the form around it, so it can be a little larger.
MAX_REQUEST_BYTES = MAX_FILE_BYTES + 64 * 1024
LONGEST_FILE_NAME = 255

router = APIRouter(tags=[Section.SUMMARY])


def refuse_large_requests(app: FastAPI) -> None:
    """Check the announced size of a request before anything else.

    The upload route has the same limit, and it also counts requests that don't announce a size.
    On its own it would answer the ones that do in plain text, not in the shared error format.
    """

    @app.middleware("http")
    async def check_announced_size(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        size = request.headers.get("content-length", "")
        if size.isdecimal() and int(size) > MAX_REQUEST_BYTES:
            return error_response(file_too_large())
        return await call_next(request)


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
        **example_error("File over 10 MB", file_too_large()),
        **example_error(
            "Not a CSV or JSON file",
            refused_file(
                UnsupportedFileTypeError("Unsupported file type. Use a .csv or .json file.")
            ),
        ),
        **example_error(
            "Unusable File, a file over one of the limits, or no file at all",
            refused_file(UnusableFileError("Missing required columns: Cycle Time, Temperature.")),
        ),
        **example_error("Storage is unavailable", storage_unavailable()),
    },
)
def create_analysis(
    request: Request,
    file: Annotated[UploadFile, File(description="A CSV or JSON file of at most 10 MB")],
    store: Store,
    settings: CurrentSettings,
) -> Response:
    if (file.size or 0) > MAX_FILE_BYTES:
        raise file_too_large()
    file_name = _clean_file_name(file.filename or "")
    if not file_name:
        raise missing_file()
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
        **example_error("Storage is unavailable", storage_unavailable()),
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
