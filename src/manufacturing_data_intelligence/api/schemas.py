"""The shape of every answer except errors, and how the documentation groups and shows them."""

from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

from fastapi.openapi.models import Example
from pydantic import BaseModel, ConfigDict, Field

from manufacturing_data_intelligence.core.validation import DataErrorCode


class Section(StrEnum):
    """The groups of endpoints in the documentation, in the order in which it shows them."""

    SUMMARY = "Summary"
    DATA_QUALITY = "Data quality"
    MACHINES = "Machines"
    PRODUCTS = "Products"


SECTION_DESCRIPTIONS = {
    Section.SUMMARY: (
        "Start here. Upload a CSV or JSON file to get the ID of its Analysis, then read the "
        "figures of the whole plant. Every other section needs an ID too. To try the API "
        "without a file, use the ID `sample`."
    ),
    Section.DATA_QUALITY: (
        "How far the source file can be trusted: how many records were valid, and each Invalid "
        "Row with the reasons why it was left out of the figures."
    ),
    Section.MACHINES: "The figures of each Machine, and of the Products it made.",
    Section.PRODUCTS: "The figures of each Product, and of the Machines that made it.",
}

type Responses = dict[int | str, dict[str, Any]]


def describe_sections() -> list[dict[str, Any]]:
    """Describe the sections in the format of OpenAPI, which calls them tags."""
    return [{"name": section, "description": SECTION_DESCRIPTIONS[section]} for section in Section]


def example_value(value: object) -> dict[str, Example]:
    """Document an example value of a parameter, which also fills in the "try it" form."""
    return {"sample": Example(value=value)}


def example_answer(content: object, status: int = 200) -> Responses:
    return {status: json_example(content)}


def json_example(content: object) -> dict[str, Any]:
    return {"content": {"application/json": {"example": content}}}


class Health(BaseModel):
    status: str
    commit: str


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


class AuditSummary(DataQuality):
    error_rate_percentage: float


class ProductionShare(CoreModel):
    """One Machine and Product pair. The share is of the Good Parts of whichever lists it."""

    good_parts: int
    defective_parts: int
    share_percentage: float


class OutputCounts(CoreModel):
    """What was made, by one Machine, of one Product, or both."""

    total_parts: int
    good_parts: int
    defective_parts: int
    total_defects: int


class ProductOnMachine(OutputCounts):
    """One Product on one Machine. The share is of the Machine's Good Parts."""

    share_percentage: float


class MachineTotals(OutputCounts):
    average_cycle_time: float | None


class MachineFigures(MachineTotals):
    products: dict[str, ProductionShare]


class ProductFigures(OutputCounts):
    machines: dict[str, ProductionShare]


class Summary(CoreModel):
    metadata: Metadata
    metrics: Metrics
    parts: Parts


class ResultsReport(Summary):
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


class SavedOutput(OutputCounts):
    pass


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
    analysis_id: UUID
    snapshot: PlantSnapshot
    report: ResultsReport


class InvalidRowsPage(BaseModel):
    """Some of the Invalid Rows. `total_rows` counts all that match the filter."""

    total_rows: int
    limit: int
    offset: int
    rows: list[InvalidRow]
