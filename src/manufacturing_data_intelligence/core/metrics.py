"""Production figures, each calculated from a Plant Snapshot by one small function."""

from collections.abc import Iterable

from manufacturing_data_intelligence.core.data_errors import DataErrorCode, InvalidRow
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


def invalid_rows(
    snapshot: PlantSnapshot, error_code: DataErrorCode | None = None
) -> list[InvalidRow]:
    """List every Invalid Row, or only those with at least one error of the given type."""
    return [
        row
        for row in snapshot.invalid_rows
        if error_code is None or any(error.code is error_code for error in row.errors)
    ]


def average_cycle_time(snapshot: PlantSnapshot, machine_id: str | None = None) -> float | None:
    """Average the whole plant, or one Machine if its ID is given.

    Return None, not zero, when there are no cycles to average. An unknown ID raises KeyError.
    """
    if machine_id is None:
        machines = list(snapshot.machines.values())
    else:
        machines = [snapshot.machines[machine_id]]
    count = sum([machine.cycle_time_count for machine in machines])
    if count == 0:
        return None
    return sum([machine.cycle_time_sum for machine in machines]) / count


def total_defects(snapshot: PlantSnapshot) -> int:
    return sum([machine.total_defects for machine in snapshot.machines.values()])


def production_count_by_machine(snapshot: PlantSnapshot) -> dict[str, int]:
    """Count Good Parts only. Machines that made none are listed with zero."""
    return {
        machine_id: machine.good_parts for machine_id, machine in sorted(snapshot.machines.items())
    }


def total_parts(snapshot: PlantSnapshot) -> int:
    return sum([machine.total_parts for machine in snapshot.machines.values()])


def good_parts(snapshot: PlantSnapshot) -> int:
    return sum([machine.good_parts for machine in snapshot.machines.values()])


def defective_parts(snapshot: PlantSnapshot) -> int:
    return sum([machine.defective_parts for machine in snapshot.machines.values()])


def outputs_by_product(snapshot: PlantSnapshot) -> dict[str, dict[str, ProductOutput]]:
    """Regroup the machines' own counts, so both views add up the same numbers."""
    outputs: dict[str, dict[str, ProductOutput]] = {}
    for machine_id, machine in snapshot.machines.items():
        for product_id, output in machine.outputs_by_product.items():
            outputs.setdefault(product_id, {})[machine_id] = output
    return outputs


def add_up(outputs: Iterable[ProductOutput]) -> ProductOutput:
    total = ProductOutput()
    for output in outputs:
        total.good_parts += output.good_parts
        total.defective_parts += output.defective_parts
        total.total_defects += output.total_defects
    return total
