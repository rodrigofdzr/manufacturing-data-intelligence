"""The Results Report: the figures of a Plant Snapshot, rounded for people to read."""

from typing import Any

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot


def build_results_report(snapshot: PlantSnapshot) -> dict[str, Any]:
    average_cycle_time = metrics.average_cycle_time(snapshot)
    return {
        "metadata": snapshot.metadata.to_dict(),
        "metrics": {
            "total_records": metrics.total_records(snapshot),
            "average_cycle_time": (
                None if average_cycle_time is None else round(average_cycle_time, 2)
            ),
            "total_defects": metrics.total_defects(snapshot),
            "production_count_by_machine": metrics.production_count_by_machine(snapshot),
            "error_rate_percentage": round(metrics.error_rate_percentage(snapshot), 2),
        },
        "parts": {
            "total_parts": metrics.total_parts(snapshot),
            "good_parts": metrics.good_parts(snapshot),
            "defective_parts": metrics.defective_parts(snapshot),
        },
        "data_quality": {
            "valid_records": metrics.valid_records(snapshot),
            "invalid_records": metrics.invalid_records(snapshot),
            "errors_by_code": metrics.errors_by_code(snapshot),
        },
    }
