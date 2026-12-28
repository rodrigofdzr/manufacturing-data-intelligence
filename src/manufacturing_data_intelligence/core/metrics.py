"""Production figures, each calculated from a Plant Snapshot by one small function."""

from collections.abc import Iterator
from dataclasses import dataclass

from manufacturing_data_intelligence.core.data_errors import DataErrorCode, InvalidRow
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot, ProductOutput


@dataclass(frozen=True)
class ProductionShare:
    """What one Machine made of one Product, and how much of the whole that is.

    The whole is the Good Parts of the Machine, or of the Product, that lists the pair.
    """

    good_parts: int
    defective_parts: int
    share_percentage: float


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
    count = sum(machine.cycle_time_count for machine in machines)
    if count == 0:
        return None
    return sum(machine.cycle_time_sum for machine in machines) / count


def total_defects(snapshot: PlantSnapshot) -> int:
    return sum(output.total_defects for output in _outputs(snapshot))


def production_count_by_machine(snapshot: PlantSnapshot) -> dict[str, int]:
    """Count Good Parts only. Machines that made none are listed with zero."""
    return {
        machine_id: sum(output.good_parts for output in outputs.values())
        for machine_id, outputs in _outputs_by_machine(snapshot).items()
    }


def total_parts_by_machine(snapshot: PlantSnapshot) -> dict[str, int]:
    return {
        machine_id: sum(output.total_parts for output in outputs.values())
        for machine_id, outputs in _outputs_by_machine(snapshot).items()
    }


def defective_parts_by_machine(snapshot: PlantSnapshot) -> dict[str, int]:
    return {
        machine_id: sum(output.defective_parts for output in outputs.values())
        for machine_id, outputs in _outputs_by_machine(snapshot).items()
    }


def total_defects_by_machine(snapshot: PlantSnapshot) -> dict[str, int]:
    return {
        machine_id: sum(output.total_defects for output in outputs.values())
        for machine_id, outputs in _outputs_by_machine(snapshot).items()
    }


def production_count_by_product(snapshot: PlantSnapshot) -> dict[str, int]:
    """Count Good Parts only. Products that had none are listed with zero."""
    return {
        product_id: sum(output.good_parts for output in outputs.values())
        for product_id, outputs in _outputs_by_product(snapshot).items()
    }


def total_parts_by_product(snapshot: PlantSnapshot) -> dict[str, int]:
    return {
        product_id: sum(output.total_parts for output in outputs.values())
        for product_id, outputs in _outputs_by_product(snapshot).items()
    }


def defective_parts_by_product(snapshot: PlantSnapshot) -> dict[str, int]:
    return {
        product_id: sum(output.defective_parts for output in outputs.values())
        for product_id, outputs in _outputs_by_product(snapshot).items()
    }


def total_defects_by_product(snapshot: PlantSnapshot) -> dict[str, int]:
    return {
        product_id: sum(output.total_defects for output in outputs.values())
        for product_id, outputs in _outputs_by_product(snapshot).items()
    }


def machine_to_product_distribution(
    snapshot: PlantSnapshot,
) -> dict[str, dict[str, ProductionShare]]:
    return {
        machine_id: _production_shares(outputs)
        for machine_id, outputs in _outputs_by_machine(snapshot).items()
    }


def product_to_machine_distribution(
    snapshot: PlantSnapshot,
) -> dict[str, dict[str, ProductionShare]]:
    return {
        product_id: _production_shares(outputs)
        for product_id, outputs in _outputs_by_product(snapshot).items()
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


def _production_shares(outputs: dict[str, ProductOutput]) -> dict[str, ProductionShare]:
    """Without any Good Parts to share out, every share is zero, like the Error Rate."""
    all_good_parts = sum(output.good_parts for output in outputs.values())
    return {
        output_id: ProductionShare(
            good_parts=output.good_parts,
            defective_parts=output.defective_parts,
            share_percentage=(
                output.good_parts / all_good_parts * 100 if all_good_parts > 0 else 0.0
            ),
        )
        for output_id, output in outputs.items()
    }


def _outputs_by_machine(snapshot: PlantSnapshot) -> dict[str, dict[str, ProductOutput]]:
    return {
        machine_id: dict(sorted(machine.outputs_by_product.items()))
        for machine_id, machine in sorted(snapshot.machines.items())
    }


def _outputs_by_product(snapshot: PlantSnapshot) -> dict[str, dict[str, ProductOutput]]:
    """Regroup the machines' own counts, so both views add up the same numbers."""
    outputs_by_product: dict[str, dict[str, ProductOutput]] = {}
    for machine_id, outputs in _outputs_by_machine(snapshot).items():
        for product_id, output in outputs.items():
            outputs_by_product.setdefault(product_id, {})[machine_id] = output
    return dict(sorted(outputs_by_product.items()))
