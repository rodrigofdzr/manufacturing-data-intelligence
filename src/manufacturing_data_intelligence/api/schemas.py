"""The shape of every response, for checking and documenting them."""

from pydantic import BaseModel


class Health(BaseModel):
    status: str


class ErrorResponse(BaseModel):
    """Every error looks like this. Programs should check `code`; `message` is for people."""

    code: str
    message: str
