"""The saved counts for one source file.

Ingestion only adds to these counters. Averages and percentages belong in metrics.
"""

from dataclasses import dataclass, field
from datetime import datetime

from manufacturing_data_intelligence.core.events import CycleEvent


@dataclass(frozen=True)
class BatchMetadata:
    source_file: str
    generated_at: datetime


@dataclass
class IngestionAudit:
    valid_records: int = 0
    invalid_records: int = 0


@dataclass
class ProductOutput:
    """What one machine made of one product."""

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


@dataclass
class Machine:
    total_records: int = 0
    cycle_time_sum: float = 0.0
    cycle_time_count: int = 0
    outputs_by_product: dict[str, ProductOutput] = field(default_factory=dict)

    def record_cycle(self, event: CycleEvent) -> None:
        self.total_records += 1
        if event.is_part:
            self.cycle_time_sum += event.cycle_time
            self.cycle_time_count += 1
        output = self.outputs_by_product.setdefault(event.product_id, ProductOutput())
        output.record_cycle(event)


@dataclass
class PlantSnapshot:
    metadata: BatchMetadata
    audit: IngestionAudit = field(default_factory=IngestionAudit)
    machines: dict[str, Machine] = field(default_factory=dict)

    def record_cycle(self, event: CycleEvent) -> None:
        self.audit.valid_records += 1
        self.machines.setdefault(event.machine_id, Machine()).record_cycle(event)
