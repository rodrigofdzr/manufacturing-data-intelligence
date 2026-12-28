"""The saved counts for one source file.

Ingestion only adds to these counters. Averages and percentages belong in metrics.
Every `to_dict` writes its keys in a fixed order, so that two saved snapshots are easy to compare.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Self

from manufacturing_data_intelligence.core.data_errors import DataErrorCode, InvalidRow
from manufacturing_data_intelligence.core.events import CycleEvent


@dataclass(frozen=True)
class BatchMetadata:
    source_file: str
    generated_at: datetime
    schema_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "generated_at": self.generated_at.isoformat(),
            "source_file": self.source_file,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        return cls(
            source_file=data["source_file"],
            generated_at=datetime.fromisoformat(data["generated_at"]),
            schema_version=data["schema_version"],
        )


@dataclass
class IngestionAudit:
    valid_records: int = 0
    invalid_records: int = 0
    # Every code starts at 0, so that a code without errors is still listed.
    errors_by_code: dict[DataErrorCode, int] = field(
        default_factory=lambda: dict.fromkeys(DataErrorCode, 0)
    )

    def record_invalid_row(self, row: InvalidRow) -> None:
        """Count the row once, but each of its errors separately."""
        self.invalid_records += 1
        for error in row.errors:
            self.errors_by_code[error.code] += 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid_records": self.valid_records,
            "invalid_records": self.invalid_records,
            "errors_by_code": {code.value: self.errors_by_code[code] for code in DataErrorCode},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        return cls(
            valid_records=data["valid_records"],
            invalid_records=data["invalid_records"],
            errors_by_code={
                DataErrorCode(code): count for code, count in data["errors_by_code"].items()
            },
        )


@dataclass
class ProductOutput:
    """What was made of one product, by one machine or by all of them."""

    good_parts: int = 0
    defective_parts: int = 0
    total_defects: int = 0

    @property
    def total_parts(self) -> int:
        """Derived, so it can't disagree with the two counts behind it."""
        return self.good_parts + self.defective_parts

    def record_cycle(self, event: CycleEvent) -> None:
        if event.is_good_part:
            self.good_parts += 1
        elif event.is_defective_part:
            self.defective_parts += 1
        self.total_defects += event.defect_count

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_parts": self.total_parts,
            "good_parts": self.good_parts,
            "defective_parts": self.defective_parts,
            "total_defects": self.total_defects,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        return cls(
            good_parts=data["good_parts"],
            defective_parts=data["defective_parts"],
            total_defects=data["total_defects"],
        )


@dataclass
class Machine:
    machine_id: str
    total_records: int = 0
    cycle_time_sum: float = 0.0
    cycle_time_count: int = 0
    outputs_by_product: dict[str, ProductOutput] = field(default_factory=dict)

    @property
    def total_parts(self) -> int:
        return self.good_parts + self.defective_parts

    @property
    def good_parts(self) -> int:
        return sum([output.good_parts for output in self.outputs_by_product.values()])

    @property
    def defective_parts(self) -> int:
        return sum([output.defective_parts for output in self.outputs_by_product.values()])

    @property
    def total_defects(self) -> int:
        return sum([output.total_defects for output in self.outputs_by_product.values()])

    def record_cycle(self, event: CycleEvent) -> None:
        self.total_records += 1
        if event.is_part:
            self.cycle_time_sum += event.cycle_time
            self.cycle_time_count += 1
        output = self.outputs_by_product.setdefault(event.product_id, ProductOutput())
        output.record_cycle(event)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_records": self.total_records,
            "cycle_time_sum": self.cycle_time_sum,
            "cycle_time_count": self.cycle_time_count,
            "outputs_by_product": {
                product_id: output.to_dict()
                for product_id, output in sorted(self.outputs_by_product.items())
            },
        }

    @classmethod
    def from_dict(cls, machine_id: str, data: dict[str, Any]) -> Self:
        """Take the ID separately, because it is saved as the machine's key, not inside it."""
        return cls(
            machine_id=machine_id,
            total_records=data["total_records"],
            cycle_time_sum=data["cycle_time_sum"],
            cycle_time_count=data["cycle_time_count"],
            outputs_by_product={
                product_id: ProductOutput.from_dict(output)
                for product_id, output in data["outputs_by_product"].items()
            },
        )


@dataclass
class PlantSnapshot:
    metadata: BatchMetadata
    ingestion_audit: IngestionAudit = field(default_factory=IngestionAudit)
    machines: dict[str, Machine] = field(default_factory=dict)
    invalid_rows: list[InvalidRow] = field(default_factory=list)

    def record_cycle(self, event: CycleEvent) -> None:
        self.ingestion_audit.valid_records += 1
        machine = self.machines.setdefault(event.machine_id, Machine(event.machine_id))
        machine.record_cycle(event)

    def record_invalid_row(self, row: InvalidRow) -> None:
        self.ingestion_audit.record_invalid_row(row)
        self.invalid_rows.append(row)

    def to_dict(self) -> dict[str, Any]:
        return {
            "metadata": self.metadata.to_dict(),
            "ingestion_audit": self.ingestion_audit.to_dict(),
            "machines": {
                machine_id: machine.to_dict()
                for machine_id, machine in sorted(self.machines.items())
            },
            "invalid_rows": [row.to_dict() for row in self.invalid_rows],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        return cls(
            metadata=BatchMetadata.from_dict(data["metadata"]),
            ingestion_audit=IngestionAudit.from_dict(data["ingestion_audit"]),
            machines={
                machine_id: Machine.from_dict(machine_id, machine)
                for machine_id, machine in data["machines"].items()
            },
            invalid_rows=[InvalidRow.from_dict(row) for row in data["invalid_rows"]],
        )
