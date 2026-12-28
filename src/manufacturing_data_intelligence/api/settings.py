"""What can differ between one place the API runs and another."""

from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Read from environment variables, or from a local `.env` file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # NoDecode stops pydantic-settings from expecting JSON, so the validator gets the plain text.
    allowed_origins: Annotated[list[str], NoDecode] = []

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_at_commas(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return [origin.strip() for origin in value.split(",") if origin.strip()]
