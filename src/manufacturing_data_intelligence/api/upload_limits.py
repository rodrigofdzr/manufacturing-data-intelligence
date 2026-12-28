"""How large an upload can be, and how larger ones are refused before they are read in full."""

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import RequestResponseEndpoint

from manufacturing_data_intelligence.api.errors import FILE_TOO_LARGE, error_response

MAX_FILE_BYTES = 10 * 1024 * 1024
# A request also holds the file's name and the form around it, so it can be a little larger.
MAX_REQUEST_BYTES = MAX_FILE_BYTES + 64 * 1024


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
            return error_response(413, "content_too_large", FILE_TOO_LARGE)
        return await call_next(request)
