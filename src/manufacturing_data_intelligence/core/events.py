"""One validated production record."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ProductionStatus(StrEnum):
    COMPLETED = "Completed"
    REJECTED = "Rejected"
    DOWNTIME = "Downtime"


@dataclass(frozen=True)
class CycleEvent:
    timestamp: datetime
    machine_id: str
    product_id: str
    cycle_time: float
    production_status: ProductionStatus
    defect_count: int
    temperature: float

    @property
    def is_part(self) -> bool:
        """Every cycle that is not Downtime makes exactly one part."""
        return self.production_status is not ProductionStatus.DOWNTIME

    @property
    def is_good_part(self) -> bool:
        return self.production_status is ProductionStatus.COMPLETED and self.defect_count == 0

    @property
    def is_defective_part(self) -> bool:
        return self.is_part and not self.is_good_part
