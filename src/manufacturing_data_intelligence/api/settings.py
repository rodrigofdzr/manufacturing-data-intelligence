"""What can differ between one place the API runs and another."""

from typing import Annotated

from fastapi import Depends, Request
from pydantic import PositiveInt, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Read from environment variables, or from a local `.env` file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # NoDecode stops pydantic-settings from expecting JSON, so the validator gets the plain text.
    allowed_origins: Annotated[list[str], NoDecode] = []

    # The version of the code. The container image sets it.
    commit: str = "unknown"

    # Without one, Analyses are kept in memory, so the API also runs without a database.
    # SecretStr shows as stars, so the text can't end up in a log by accident.
    database_connection_string: SecretStr = SecretStr("")

    # Every error of an uploaded file is saved and returned. Without a limit, a small file with
    # nothing but errors would need more memory than the API has.
    max_field_errors: PositiveInt = 20_000
    # The same goes for a file in which every row has a new Machine or Product.
    max_pairs: PositiveInt = 10_000

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_at_commas(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return [origin.strip() for origin in value.split(",") if origin.strip()]


# `async`, so that `/health` doesn't need a worker thread.
async def get_settings(request: Request) -> Settings:
    """Return the settings that `create_app` was given."""
    settings: Settings = request.app.state.settings
    return settings


CurrentSettings = Annotated[Settings, Depends(get_settings)]
