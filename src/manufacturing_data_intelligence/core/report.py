"""The Results Report: the figures of a Plant Snapshot, rounded for people to read.

The sections with their own function are also served separately by the API, so both always agree.
"""

from typing import Any

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.metrics import ProductionShare
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot


def build_results_report(snapshot: PlantSnapshot) -> dict[str, Any]:
    return {
        "metadata": snapshot.metadata.to_dict(),
        "metrics": {
            "total_records": metrics.total_records(snapshot),
            "average_cycle_time": _round_average(metrics.average_cycle_time(snapshot)),
            "total_defects": metrics.total_defects(snapshot),
            "production_count_by_machine": metrics.production_count_by_machine(snapshot),
            "error_rate_percentage": round(metrics.error_rate_percentage(snapshot), 2),
        },
        "parts": {
            "total_parts": metrics.total_parts(snapshot),
            "good_parts": metrics.good_parts(snapshot),
            "defective_parts": metrics.defective_parts(snapshot),
        },
        "data_quality": data_quality_section(snapshot),
        "machines": machines_section(snapshot),
        "products": products_section(snapshot),
    }


def data_quality_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    return {
        "valid_records": metrics.valid_records(snapshot),
        "invalid_records": metrics.invalid_records(snapshot),
        "errors_by_code": metrics.errors_by_code(snapshot),
    }


def machines_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    shares = metrics.machine_to_product_distribution(snapshot)
    return {
        machine_id: {
            "total_parts": machine.total_parts,
            "good_parts": machine.good_parts,
            "defective_parts": machine.defective_parts,
            "total_defects": machine.total_defects,
            "average_cycle_time": _round_average(metrics.average_cycle_time(snapshot, machine_id)),
            "products": _shares(shares[machine_id]),
        }
        for machine_id, machine in sorted(snapshot.machines.items())
    }


def products_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    shares = metrics.product_to_machine_distribution(snapshot)
    return {
        product_id: {
            "total_parts": output.total_parts,
            "good_parts": output.good_parts,
            "defective_parts": output.defective_parts,
            "total_defects": output.total_defects,
            "machines": _shares(shares[product_id]),
        }
        for product_id, output in metrics.output_by_product(snapshot).items()
    }


def _shares(shares: dict[str, ProductionShare]) -> dict[str, Any]:
    return {
        output_id: {
            "good_parts": share.good_parts,
            "defective_parts": share.defective_parts,
            "share_percentage": round(share.share_percentage, 2),
        }
        for output_id, share in shares.items()
    }


def _round_average(average: float | None) -> float | None:
    return None if average is None else round(average, 2)
