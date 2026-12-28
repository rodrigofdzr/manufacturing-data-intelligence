"""The shape of every response, for checking and documenting them."""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from manufacturing_data_intelligence.core.data_errors import DataErrorCode


class Health(BaseModel):
    status: str
    commit: str


class ErrorResponse(BaseModel):
    """Every error looks like this. Programs should check `code`; `message` is for people."""

    code: str
    message: str


class CoreModel(BaseModel):
    """Describes something the core builds.

    Extra fields are an error. Otherwise a figure added to the core but not here would be dropped
    from the response without anyone noticing.
    """

    model_config = ConfigDict(extra="forbid")


class Metadata(CoreModel):
    schema_version: str
    # Kept as text, so that it is written exactly as in the saved files.
    generated_at: Annotated[str, Field(json_schema_extra={"format": "date-time"})]
    source_file: str


class Metrics(CoreModel):
    total_records: int
    average_cycle_time: float | None
    total_defects: int
    production_count_by_machine: dict[str, int]
    error_rate_percentage: float


class Parts(CoreModel):
    total_parts: int
    good_parts: int
    defective_parts: int


class DataQuality(CoreModel):
    valid_records: int
    invalid_records: int
    errors_by_code: dict[DataErrorCode, int]


class ProductionShare(CoreModel):
    """One Machine and Product pair. The share is of the Good Parts of whichever lists it."""

    good_parts: int
    defective_parts: int
    share_percentage: float


class MachineFigures(CoreModel):
    total_parts: int
    good_parts: int
    defective_parts: int
    total_defects: int
    average_cycle_time: float | None
    products: dict[str, ProductionShare]


class ProductFigures(CoreModel):
    total_parts: int
    good_parts: int
    defective_parts: int
    total_defects: int
    machines: dict[str, ProductionShare]


class ResultsReport(CoreModel):
    metadata: Metadata
    metrics: Metrics
    parts: Parts
    data_quality: DataQuality
    machines: dict[str, MachineFigures]
    products: dict[str, ProductFigures]


class FieldError(CoreModel):
    # Empty when the problem is the whole row, as with a Duplicate Record.
    field: str | None
    code: DataErrorCode
    raw_value: Any
    message: str


class InvalidRow(CoreModel):
    row_number: int
    errors: list[FieldError]


class SavedOutput(CoreModel):
    total_parts: int
    good_parts: int
    defective_parts: int
    total_defects: int


class SavedMachine(CoreModel):
    """The exact counts. Averages and shares are only in the Results Report."""

    total_records: int
    cycle_time_sum: float
    cycle_time_count: int
    outputs_by_product: dict[str, SavedOutput]


class PlantSnapshot(CoreModel):
    metadata: Metadata
    ingestion_audit: DataQuality
    machines: dict[str, SavedMachine]
    invalid_rows: list[InvalidRow]


class CreatedAnalysis(BaseModel):
    analysis_id: str
    snapshot: PlantSnapshot


class InvalidRowsPage(BaseModel):
    """Some of the Invalid Rows. `total_rows` counts all that match the filter."""

    total_rows: int
    limit: int
    offset: int
    rows: list[InvalidRow]
