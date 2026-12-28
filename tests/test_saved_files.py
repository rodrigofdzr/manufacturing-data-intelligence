"""What the saved snapshot, report and files look like to someone reading them."""

import json
from datetime import UTC, datetime
from pathlib import Path

from manufacturing_data_intelligence.core.ingestion import analyze_csv
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot

GENERATED_AT = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
HEADER = "Timestamp,Machine ID,Product ID,Cycle Time,Production Status,Defect Count,Temperature"
# Machines and products are deliberately out of order.
ROWS = [
    "2026-01-01 08:00:00,MC-002,PRD-002,10.125,Completed,0,40.0",
    "2026-01-01 08:01:00,MC-002,PRD-001,20.0,Rejected,2,40.0",
    "2026-01-01 08:02:00,MC-001,PRD-001,30.0,Completed,0,40.0",
    "2026-01-01 08:03:00,MC-001,PRD-001,99.0,Downtime,1,40.0",
]
EXPECTED_SNAPSHOT = {
    "metadata": {
        "schema_version": "1.0",
        "generated_at": "2026-01-01T12:00:00+00:00",
        "source_file": "production.csv",
    },
    "ingestion_audit": {"valid_records": 4, "invalid_records": 0},
    "machines": {
        "MC-001": {
            "total_records": 2,
            "cycle_time_sum": 30.0,
            "cycle_time_count": 1,
            "outputs_by_product": {
                "PRD-001": {
                    "total_parts": 1,
                    "good_parts": 1,
                    "defective_parts": 0,
                    "total_defects": 1,
                },
            },
        },
        "MC-002": {
            "total_records": 2,
            "cycle_time_sum": 30.125,
            "cycle_time_count": 2,
            "outputs_by_product": {
                "PRD-001": {
                    "total_parts": 1,
                    "good_parts": 0,
                    "defective_parts": 1,
                    "total_defects": 2,
                },
                "PRD-002": {
                    "total_parts": 1,
                    "good_parts": 1,
                    "defective_parts": 0,
                    "total_defects": 0,
                },
            },
        },
    },
}


def analyze_rows(folder: Path) -> PlantSnapshot:
    source = folder / "production.csv"
    source.write_text("\n".join([HEADER, *ROWS]) + "\n", encoding="utf-8")
    return analyze_csv(source, GENERATED_AT)


def test_snapshot_keeps_a_fixed_order_and_full_precision(tmp_path: Path) -> None:
    saved = json.dumps(analyze_rows(tmp_path).to_dict())

    # Comparing text also compares the order of the keys.
    assert saved == json.dumps(EXPECTED_SNAPSHOT)


def test_saved_snapshot_loads_without_losing_anything(tmp_path: Path) -> None:
    snapshot = analyze_rows(tmp_path)

    loaded = PlantSnapshot.from_dict(json.loads(json.dumps(snapshot.to_dict())))

    assert loaded == snapshot
