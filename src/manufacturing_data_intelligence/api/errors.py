"""Every error the API answers: its status, code and message, and how it is documented.

Each error is made by one function. The routes raise what it returns and the documentation shows it,
so the two always agree.
"""

from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from manufacturing_data_intelligence.api.schemas import Responses, json_example
from manufacturing_data_intelligence.api.storage import StorageUnavailableError
from manufacturing_data_intelligence.core.ingestion import TooManyErrorsError, TooManyPairsError
from manufacturing_data_intelligence.core.readers import UnsupportedFileTypeError, UnusableFileError

RETRY_AFTER_SECONDS = 60

# The status and code for each reason to refuse a whole file. The error itself has the message.
REFUSED_FILES: dict[type[Exception], tuple[int, str]] = {
    UnsupportedFileTypeError: (415, "unsupported_file_type"),
    UnusableFileError: (422, "unusable_file"),
    TooManyErrorsError: (422, "too_many_errors"),
    TooManyPairsError: (422, "too_many_pairs"),
}


class ErrorResponse(BaseModel):
    """Every error looks like this. Programs should check `code`; `message` is for people."""

    code: str
    message: str


class ApiError(Exception):
    """An error that the API answers on purpose, with its own code."""

    def __init__(
        self, status: int, code: str, message: str, headers: Mapping[str, str] | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers


def analysis_not_found(analysis_id: object) -> ApiError:
    message = f"There is no Analysis with the ID '{analysis_id}'"
    return ApiError(404, "analysis_not_found", message)


def machine_not_found(machine_id: str) -> ApiError:
    return ApiError(404, "machine_not_found", f"This Analysis has no Machine '{machine_id}'")


def product_not_found(product_id: str) -> ApiError:
    return ApiError(404, "product_not_found", f"This Analysis has no Product '{product_id}'")


def product_not_on_machine(machine_id: str, product_id: str) -> ApiError:
    message = f"Machine '{machine_id}' made no Product '{product_id}'"
    return ApiError(404, "product_not_found", message)


def invalid_request(message: str) -> ApiError:
    return ApiError(422, "invalid_request", message)


def missing_file() -> ApiError:
    return invalid_request("Send a CSV or JSON file, with its name, in a form field named 'file'.")


def file_too_large() -> ApiError:
    return ApiError(413, "content_too_large", "The file is larger than 10 MB.")


def refused_file(error: Exception) -> ApiError:
    """Answer one of the errors in `REFUSED_FILES`, which the core raises."""
    status, code = REFUSED_FILES[type(error)]
    return ApiError(status, code, str(error))


def storage_unavailable() -> ApiError:
    # No promise of when. A database that used up its free hours only comes back next month.
    message = (
        "Analyses can't be saved or looked up right now. Try again later. "
        "The sample Analysis still works."
    )
    headers = {"Retry-After": str(RETRY_AFTER_SECONDS)}
    return ApiError(503, "storage_unavailable", message, headers)


def example_error(description: str, error: ApiError) -> Responses:
    """Document an error. The description covers every error with the same status."""
    example = json_example(_content(error))
    return {error.status: {"model": ErrorResponse, "description": description, **example}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def handle_api_error(request: Request, error: ApiError) -> JSONResponse:
        return error_response(error)

    def handle_refused_file(request: Request, error: Exception) -> JSONResponse:
        return error_response(refused_file(error))

    for error_type in REFUSED_FILES:
        app.add_exception_handler(error_type, handle_refused_file)

    @app.exception_handler(StorageUnavailableError)
    def handle_unavailable_storage(
        request: Request, error: StorageUnavailableError
    ) -> JSONResponse:
        return error_response(storage_unavailable())

    @app.exception_handler(HTTPException)
    def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
        """Raised by the framework itself, for example for an unknown address."""
        # Only uploads have a size limit, so the message can say what is too large.
        if error.status_code == 413:
            return error_response(file_too_large())
        code = HTTPStatus(error.status_code).name.lower()
        return error_response(ApiError(error.status_code, code, error.detail, error.headers))

    @app.exception_handler(RequestValidationError)
    def handle_invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        problems = error.errors()
        # An uploaded file is the only body the API reads. The framework's own message about it
        # would name Python classes.
        if any(problem["loc"][0] == "body" for problem in problems):
            return error_response(missing_file())
        # The last part of a location is the name of the parameter.
        messages = [f"{problem['loc'][-1]}: {problem['msg']}" for problem in problems]
        return error_response(invalid_request("; ".join(messages)))

    @app.exception_handler(Exception)
    def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
        """Keep the details out of the response. The server still logs them."""
        message = "Something went wrong. Try again later."
        return error_response(ApiError(500, "internal_server_error", message))


def error_response(error: ApiError) -> JSONResponse:
    return JSONResponse(_content(error), error.status, error.headers)


def _content(error: ApiError) -> dict[str, str]:
    return ErrorResponse(code=error.code, message=error.message).model_dump()
