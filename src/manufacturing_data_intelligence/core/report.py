"""The Results Report: the figures of a Plant Snapshot, rounded for people to read.

The API also serves its parts separately. They come from the same functions, so both always agree.
"""

from typing import Any

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.snapshot import Machine, PlantSnapshot, ProductOutput


def build_results_report(snapshot: PlantSnapshot) -> dict[str, Any]:
    return {
        **summary_section(snapshot),
        "data_quality": data_quality_section(snapshot),
        "machines": machines_section(snapshot),
        "products": products_section(snapshot),
    }


def summary_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    """The start of the report: the figures of the whole plant, without any breakdowns."""
    return {
        "metadata": snapshot.metadata.to_dict(),
        "metrics": metrics_section(snapshot),
        "parts": parts_section(snapshot),
    }


def metrics_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    return {
        "total_records": metrics.total_records(snapshot),
        "average_cycle_time": _round_average(metrics.average_cycle_time(snapshot)),
        "total_defects": metrics.total_defects(snapshot),
        "production_count_by_machine": metrics.production_count_by_machine(snapshot),
        "error_rate_percentage": _error_rate(snapshot),
    }


def parts_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    return {
        "total_parts": metrics.total_parts(snapshot),
        "good_parts": metrics.good_parts(snapshot),
        "defective_parts": metrics.defective_parts(snapshot),
    }


def data_quality_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    return {
        "valid_records": metrics.valid_records(snapshot),
        "invalid_records": metrics.invalid_records(snapshot),
        "errors_by_code": metrics.errors_by_code(snapshot),
    }


def audit_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    """The data quality together with the Error Rate, which the report lists in its metrics."""
    return {**data_quality_section(snapshot), "error_rate_percentage": _error_rate(snapshot)}


def machine_totals_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    """Every Machine without its Products."""
    return {
        machine_id: {
            **_output_counts(machine),
            "average_cycle_time": _round_average(metrics.average_cycle_time(snapshot, machine_id)),
        }
        for machine_id, machine in sorted(snapshot.machines.items())
    }


def machines_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    return {
        machine_id: {
            **totals,
            "products": _shares(
                snapshot.machines[machine_id].outputs_by_product, totals["good_parts"]
            ),
        }
        for machine_id, totals in machine_totals_section(snapshot).items()
    }


def product_totals_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    """Every Product without the Machines that made it."""
    return {
        product_id: _output_counts(metrics.add_up(outputs.values()))
        for product_id, outputs in sorted(metrics.outputs_by_product(snapshot).items())
    }


def products_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    outputs = metrics.outputs_by_product(snapshot)
    return {
        product_id: {**totals, "machines": _shares(outputs[product_id], totals["good_parts"])}
        for product_id, totals in product_totals_section(snapshot).items()
    }


def product_on_machine_section(
    snapshot: PlantSnapshot, machine_id: str, product_id: str
) -> dict[str, Any]:
    """One Product on one Machine. If the Machine didn't make it, this raises KeyError."""
    machine = snapshot.machines[machine_id]
    output = machine.outputs_by_product[product_id]
    return {
        **_output_counts(output),
        "share_percentage": _share_percentage(output, machine.good_parts),
    }


def _output_counts(output: Machine | ProductOutput) -> dict[str, int]:
    return {
        "total_parts": output.total_parts,
        "good_parts": output.good_parts,
        "defective_parts": output.defective_parts,
        "total_defects": output.total_defects,
    }


def _shares(outputs: dict[str, ProductOutput], all_good_parts: int) -> dict[str, Any]:
    return {
        output_id: {
            "good_parts": output.good_parts,
            "defective_parts": output.defective_parts,
            "share_percentage": _share_percentage(output, all_good_parts),
        }
        for output_id, output in sorted(outputs.items())
    }


def _share_percentage(output: ProductOutput, all_good_parts: int) -> float:
    """Without any Good Parts to share out, every share is zero, like the Error Rate."""
    return round(output.good_parts / all_good_parts * 100, 2) if all_good_parts > 0 else 0.0


def _error_rate(snapshot: PlantSnapshot) -> float:
    return round(metrics.error_rate_percentage(snapshot), 2)


def _round_average(average: float | None) -> float | None:
    return None if average is None else round(average, 2)
