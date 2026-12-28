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
    total_parts = metrics.total_parts_by_machine(snapshot)
    good_parts = metrics.production_count_by_machine(snapshot)
    defective_parts = metrics.defective_parts_by_machine(snapshot)
    total_defects = metrics.total_defects_by_machine(snapshot)
    return {
        machine_id: {
            "total_parts": total_parts[machine_id],
            "good_parts": good_parts[machine_id],
            "defective_parts": defective_parts[machine_id],
            "total_defects": total_defects[machine_id],
            "average_cycle_time": _round_average(metrics.average_cycle_time(snapshot, machine_id)),
            "products": _shares(shares),
        }
        for machine_id, shares in metrics.machine_to_product_distribution(snapshot).items()
    }


def products_section(snapshot: PlantSnapshot) -> dict[str, Any]:
    total_parts = metrics.total_parts_by_product(snapshot)
    good_parts = metrics.production_count_by_product(snapshot)
    defective_parts = metrics.defective_parts_by_product(snapshot)
    total_defects = metrics.total_defects_by_product(snapshot)
    return {
        product_id: {
            "total_parts": total_parts[product_id],
            "good_parts": good_parts[product_id],
            "defective_parts": defective_parts[product_id],
            "total_defects": total_defects[product_id],
            "machines": _shares(shares),
        }
        for product_id, shares in metrics.product_to_machine_distribution(snapshot).items()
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
