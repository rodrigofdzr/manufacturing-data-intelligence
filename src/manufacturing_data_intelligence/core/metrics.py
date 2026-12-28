"""Production figures, each calculated from a Plant Snapshot by one small function."""

from collections.abc import Iterator

from manufacturing_data_intelligence.core.data_errors import DataErrorCode
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot, ProductOutput


def total_records(snapshot: PlantSnapshot) -> int:
    return valid_records(snapshot) + invalid_records(snapshot)


def valid_records(snapshot: PlantSnapshot) -> int:
    return snapshot.ingestion_audit.valid_records


def invalid_records(snapshot: PlantSnapshot) -> int:
    return snapshot.ingestion_audit.invalid_records


def errors_by_code(snapshot: PlantSnapshot) -> dict[DataErrorCode, int]:
    """Count errors, not rows: one Invalid Row can add several."""
    return dict(snapshot.ingestion_audit.errors_by_code)


def error_rate_percentage(snapshot: PlantSnapshot) -> float:
    records = total_records(snapshot)
    if records == 0:
        return 0.0
    return invalid_records(snapshot) / records * 100


def average_cycle_time(snapshot: PlantSnapshot) -> float | None:
    """Return None, not zero, when there are no cycles to average."""
    machines = snapshot.machines.values()
    count = sum(machine.cycle_time_count for machine in machines)
    if count == 0:
        return None
    return sum(machine.cycle_time_sum for machine in machines) / count


def total_defects(snapshot: PlantSnapshot) -> int:
    return sum(output.total_defects for output in _outputs(snapshot))


def production_count_by_machine(snapshot: PlantSnapshot) -> dict[str, int]:
    """Count Good Parts only. Machines that made none are listed with zero."""
    return {
        machine_id: sum(output.good_parts for output in machine.outputs_by_product.values())
        for machine_id, machine in sorted(snapshot.machines.items())
    }


def total_parts(snapshot: PlantSnapshot) -> int:
    return sum(output.total_parts for output in _outputs(snapshot))


def good_parts(snapshot: PlantSnapshot) -> int:
    return sum(output.good_parts for output in _outputs(snapshot))


def defective_parts(snapshot: PlantSnapshot) -> int:
    return sum(output.defective_parts for output in _outputs(snapshot))


def _outputs(snapshot: PlantSnapshot) -> Iterator[ProductOutput]:
    for machine in snapshot.machines.values():
        yield from machine.outputs_by_product.values()
