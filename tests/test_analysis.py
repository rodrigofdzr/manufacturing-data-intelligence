"""A source file goes in; a Plant Snapshot and its metrics come out."""

import tracemalloc
from datetime import UTC, datetime
from pathlib import Path

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.readers import read_csv
from manufacturing_data_intelligence.core.snapshot import (
    BatchMetadata,
    IngestionAudit,
    PlantSnapshot,
)

HEADER = "Timestamp,Machine ID,Product ID,Cycle Time,Production Status,Defect Count,Temperature"
GENERATED_AT = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def analyze(folder: Path, *rows: str) -> PlantSnapshot:
    source = folder / "production.csv"
    source.write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8")
    with source.open("rb") as file:
        return analyze_file(file, source.name, GENERATED_AT)


def test_every_source_record_is_counted(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        "2026-01-01 08:00:00,MC-001,PRD-001,10.0,Completed,0,40.0",
        "2026-01-01 08:01:00,MC-002,PRD-001,20.0,Completed,0,40.0",
        "2026-01-01 08:02:00,MC-001,PRD-002,30.0,Downtime,0,40.0",
    )

    assert metrics.total_records(snapshot) == 3


def test_each_machine_knows_its_own_id(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        "2026-01-01 08:00:00,MC-001,PRD-001,10.0,Completed,0,40.0",
        "2026-01-01 08:01:00,MC-002,PRD-001,20.0,Completed,0,40.0",
    )

    assert [machine.machine_id for machine in snapshot.machines.values()] == ["MC-001", "MC-002"]


def test_production_count_includes_only_good_parts(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        "2026-01-01 08:00:00,MC-002,PRD-001,10.0,Completed,0,40.0",
        "2026-01-01 08:01:00,MC-001,PRD-001,10.0,Completed,0,40.0",
        "2026-01-01 08:02:00,MC-001,PRD-002,10.0,Completed,0,40.0",
        "2026-01-01 08:03:00,MC-001,PRD-001,10.0,Completed,2,40.0",
        "2026-01-01 08:04:00,MC-001,PRD-001,10.0,Rejected,0,40.0",
        "2026-01-01 08:05:00,MC-001,PRD-001,10.0,Downtime,0,40.0",
        "2026-01-01 08:06:00,MC-003,PRD-001,10.0,Rejected,1,40.0",
    )

    counts = metrics.production_count_by_machine(snapshot)

    assert list(counts.items()) == [("MC-001", 2), ("MC-002", 1), ("MC-003", 0)]


def test_total_parts_are_the_good_and_defective_parts(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        "2026-01-01 08:00:00,MC-001,PRD-001,10.0,Completed,0,40.0",
        "2026-01-01 08:01:00,MC-001,PRD-002,10.0,Completed,0,40.0",
        "2026-01-01 08:02:00,MC-002,PRD-001,10.0,Completed,0,40.0",
        "2026-01-01 08:03:00,MC-001,PRD-001,10.0,Completed,3,40.0",
        "2026-01-01 08:04:00,MC-002,PRD-001,10.0,Rejected,0,40.0",
        "2026-01-01 08:05:00,MC-002,PRD-001,10.0,Downtime,0,40.0",
    )

    assert metrics.good_parts(snapshot) == 3
    assert metrics.defective_parts(snapshot) == 2
    assert metrics.total_parts(snapshot) == 5


def test_total_defects_adds_every_defect_count_even_from_downtime(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        "2026-01-01 08:00:00,MC-001,PRD-001,10.0,Completed,2,40.0",
        "2026-01-01 08:01:00,MC-002,PRD-001,10.0,Rejected,3,40.0",
        "2026-01-01 08:02:00,MC-002,PRD-002,10.0,Downtime,1,40.0",
    )

    assert metrics.total_defects(snapshot) == 6


def test_average_cycle_time_leaves_out_downtime(tmp_path: Path) -> None:
    # Averaging the two machines' own averages (15 and 60) would give 37.5.
    snapshot = analyze(
        tmp_path,
        "2026-01-01 08:00:00,MC-001,PRD-001,10.0,Completed,0,40.0",
        "2026-01-01 08:01:00,MC-001,PRD-001,20.0,Rejected,1,40.0",
        "2026-01-01 08:02:00,MC-002,PRD-001,60.0,Completed,0,40.0",
        "2026-01-01 08:03:00,MC-002,PRD-001,500.0,Downtime,0,40.0",
    )

    assert metrics.average_cycle_time(snapshot) == 30.0


def test_average_cycle_time_is_empty_when_every_cycle_is_downtime(tmp_path: Path) -> None:
    snapshot = analyze(tmp_path, "2026-01-01 08:00:00,MC-001,PRD-001,10.0,Downtime,0,40.0")

    assert metrics.average_cycle_time(snapshot) is None


def test_error_rate_is_the_share_of_invalid_records() -> None:
    snapshot = PlantSnapshot(
        BatchMetadata("production.csv", GENERATED_AT),
        ingestion_audit=IngestionAudit(valid_records=7, invalid_records=1),
    )

    assert metrics.error_rate_percentage(snapshot) == 12.5


def test_error_rate_is_zero_for_a_file_without_records(tmp_path: Path) -> None:
    assert metrics.error_rate_percentage(analyze(tmp_path)) == 0.0


def test_csv_is_streamed(tmp_path: Path) -> None:
    source = tmp_path / "large.csv"
    row = "2026-01-01 08:00:00,MC-001,PRD-001,10.0,Completed,0,40.0\n"
    source.write_text(f"{HEADER}\n" + row * 20_000, encoding="utf-8")

    tracemalloc.start()
    try:
        with source.open("rb") as file:
            record_count = sum(1 for _ in read_csv(file))
        _, peak_memory = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert record_count == 20_000
    assert peak_memory < source.stat().st_size / 4
