"""The one place that turns errors into responses, so that they all look the same."""

from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from manufacturing_data_intelligence.api.schemas import ErrorResponse
from manufacturing_data_intelligence.api.storage import StorageUnavailableError
from manufacturing_data_intelligence.core.file_errors import (
    TooManyErrorsError,
    TooManyPairsError,
    UnsupportedFileTypeError,
    UnusableFileError,
)

MISSING_FILE = "Send a CSV or JSON file, with its name, in a form field named 'file'."
FILE_TOO_LARGE = "The file is larger than 10 MB."
# No promise of when. A database that used up its free hours only comes back next month.
STORAGE_UNAVAILABLE = (
    "Analyses can't be saved or looked up right now. Try again later. "
    "The sample Analysis still works."
)
RETRY_AFTER_SECONDS = 60


class ApiError(Exception):
    """An error that the API answers on purpose, with its own code."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def handle_api_error(request: Request, error: ApiError) -> JSONResponse:
        return error_response(error.status, error.code, error.message)

    @app.exception_handler(UnsupportedFileTypeError)
    def handle_unsupported_type(request: Request, error: UnsupportedFileTypeError) -> JSONResponse:
        return error_response(415, "unsupported_file_type", str(error))

    @app.exception_handler(UnusableFileError)
    def handle_unusable_file(request: Request, error: UnusableFileError) -> JSONResponse:
        return error_response(422, "unusable_file", str(error))

    @app.exception_handler(TooManyErrorsError)
    def handle_too_many_errors(request: Request, error: TooManyErrorsError) -> JSONResponse:
        return error_response(422, "too_many_errors", str(error))

    @app.exception_handler(TooManyPairsError)
    def handle_too_many_pairs(request: Request, error: TooManyPairsError) -> JSONResponse:
        return error_response(422, "too_many_pairs", str(error))

    @app.exception_handler(StorageUnavailableError)
    def handle_unavailable_storage(
        request: Request, error: StorageUnavailableError
    ) -> JSONResponse:
        headers = {"Retry-After": str(RETRY_AFTER_SECONDS)}
        return error_response(503, "storage_unavailable", STORAGE_UNAVAILABLE, headers)

    @app.exception_handler(HTTPException)
    def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
        """Raised by the framework itself, for example for an unknown address."""
        code = HTTPStatus(error.status_code).name.lower()
        # Only uploads have a size limit, so the message can say what is too large.
        message = FILE_TOO_LARGE if error.status_code == 413 else error.detail
        return error_response(error.status_code, code, message, error.headers)

    @app.exception_handler(RequestValidationError)
    def handle_invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        problems = error.errors()
        # An uploaded file is the only body the API reads. The framework's own message about it
        # would name Python classes.
        if any(problem["loc"][0] == "body" for problem in problems):
            return error_response(422, "invalid_request", MISSING_FILE)
        # The last part of a location is the name of the parameter.
        messages = [f"{problem['loc'][-1]}: {problem['msg']}" for problem in problems]
        return error_response(422, "invalid_request", "; ".join(messages))

    @app.exception_handler(Exception)
    def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
        """Keep the details out of the response. The server still logs them."""
        message = "Something went wrong. Try again later."
        return error_response(500, "internal_server_error", message)


def error_response(
    status: int, code: str, message: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    content = ErrorResponse(code=code, message=message).model_dump()
    return JSONResponse(content, status, headers)
