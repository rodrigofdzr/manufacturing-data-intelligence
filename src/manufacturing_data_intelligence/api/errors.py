"""The one place that turns errors into responses, so that they all look the same."""

from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from manufacturing_data_intelligence.api.schemas import ErrorResponse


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
        return _error_response(error.status, error.code, error.message)

    @app.exception_handler(HTTPException)
    def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
        """Raised by the framework itself, for example for an unknown address."""
        code = HTTPStatus(error.status_code).name.lower()
        return _error_response(error.status_code, code, error.detail, error.headers)

    @app.exception_handler(RequestValidationError)
    def handle_invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        # The last part of a location is the name of the parameter.
        problems = [f"{problem['loc'][-1]}: {problem['msg']}" for problem in error.errors()]
        return _error_response(422, "invalid_request", "; ".join(problems))

    @app.exception_handler(Exception)
    def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
        """Keep the details out of the response. The server still logs them."""
        message = "Something went wrong. Try again later."
        return _error_response(500, "internal_server_error", message)


def _error_response(
    status: int, code: str, message: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    content = ErrorResponse(code=code, message=message).model_dump()
    return JSONResponse(content, status, headers)
