"""Turn a source file into a Plant Snapshot."""

from datetime import datetime
from pathlib import Path
from typing import Any

from manufacturing_data_intelligence.core.events import CycleEvent, ProductionStatus
from manufacturing_data_intelligence.core.readers import read_csv
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot


def analyze_csv(source: Path, generated_at: datetime) -> PlantSnapshot:
    snapshot = PlantSnapshot(BatchMetadata(source.name, generated_at))
    for row in read_csv(source):
        snapshot.record_cycle(parse_cycle_event(row))
    return snapshot


def parse_cycle_event(row: dict[str, Any]) -> CycleEvent:
    """Convert a raw row that is known to be valid. Any other row raises an error."""
    return CycleEvent(
        timestamp=datetime.fromisoformat(row["Timestamp"]),
        machine_id=row["Machine ID"],
        product_id=row["Product ID"],
        cycle_time=float(row["Cycle Time"]),
        production_status=ProductionStatus(row["Production Status"]),
        defect_count=int(row["Defect Count"]),
        temperature=float(row["Temperature"]),
    )
