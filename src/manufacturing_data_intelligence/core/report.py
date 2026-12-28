"""The Results Report: the figures of a Plant Snapshot, rounded for people to read.

The sections with their own function are also served separately by the API, so both always agree.
"""

from typing import Any

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot, ProductOutput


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


def machines_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    return {
        machine_id: {
            "total_parts": machine.total_parts,
            "good_parts": machine.good_parts,
            "defective_parts": machine.defective_parts,
            "total_defects": machine.total_defects,
            "average_cycle_time": _round_average(metrics.average_cycle_time(snapshot, machine_id)),
            "products": _shares(machine.outputs_by_product, machine.good_parts),
        }
        for machine_id, machine in sorted(snapshot.machines.items())
    }


def products_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    section = {}
    for product_id, outputs in sorted(metrics.outputs_by_product(snapshot).items()):
        total = metrics.add_up(outputs.values())
        section[product_id] = {
            "total_parts": total.total_parts,
            "good_parts": total.good_parts,
            "defective_parts": total.defective_parts,
            "total_defects": total.total_defects,
            "machines": _shares(outputs, total.good_parts),
        }
    return section


def _shares(outputs: dict[str, ProductOutput], all_good_parts: int) -> dict[str, Any]:
    """Without any Good Parts to share out, every share is zero, like the Error Rate."""
    return {
        output_id: {
            "good_parts": output.good_parts,
            "defective_parts": output.defective_parts,
            "share_percentage": (
                round(output.good_parts / all_good_parts * 100, 2) if all_good_parts > 0 else 0.0
            ),
        }
        for output_id, output in sorted(outputs.items())
    }


def _error_rate(snapshot: PlantSnapshot) -> float:
    return round(metrics.error_rate_percentage(snapshot), 2)


def _round_average(average: float | None) -> float | None:
    return None if average is None else round(average, 2)
