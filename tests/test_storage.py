"""What every kind of storage must do. The tests run against each one in the `store` fixture."""

import json
import re
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest

from manufacturing_data_intelligence.api.storage import (
    InMemorySnapshotStore,
    SnapshotStore,
    keep_analysis,
)
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot

NOW = datetime(2026, 1, 31, 12, 0, tzinfo=UTC)
HEADER = "Timestamp,Machine ID,Product ID,Cycle Time,Production Status,Defect Count,Temperature"


@pytest.fixture(params=[InMemorySnapshotStore])
def store(request: pytest.FixtureRequest) -> SnapshotStore:
    empty_store: SnapshotStore = request.param()
    return empty_store


def snapshot_of(file_name: str) -> PlantSnapshot:
    """Build a Plant Snapshot with a valid record, an Invalid Row and text that is not English."""
    rows = [
        "2026-01-01 08:00:00,Máquina 1,製品,10.1,Completed,0,40",
        "2026-01-01 08:01:00,Máquina 1,製品,-5,Completed,0,",
    ]
    content = "\n".join([HEADER, *rows]).encode("utf-8")
    return analyze_file(BytesIO(content), file_name, NOW)


def test_saved_analysis_is_found_unchanged(store: SnapshotStore) -> None:
    store.save("first", snapshot_of("first.csv"), created_at=NOW)
    store.save("second", snapshot_of("second.csv"), created_at=NOW)

    assert store.find("first") == snapshot_of("first.csv")
    assert store.find("second") == snapshot_of("second.csv")


def test_unknown_id_is_not_found(store: SnapshotStore) -> None:
    store.save("first", snapshot_of("first.csv"), created_at=NOW)

    assert store.find("other") is None


def test_each_analysis_gets_its_own_id(store: SnapshotStore) -> None:
    ids = [keep_analysis(store, snapshot_of(f"{n}.csv"), now=NOW) for n in range(20)]

    assert len(set(ids)) == 20
    # 32 hexadecimal digits hold 128 random bits, too many to guess.
    assert all(re.fullmatch("[0-9a-f]{32}", analysis_id) for analysis_id in ids)
    assert store.find(ids[7]) == snapshot_of("7.csv")


def test_new_analysis_removes_those_older_than_seven_days(store: SnapshotStore) -> None:
    week = timedelta(days=7)
    too_old = keep_analysis(store, snapshot_of("old.csv"), now=NOW - week - timedelta(seconds=1))
    just_in_time = keep_analysis(store, snapshot_of("week.csv"), now=NOW - week)
    assert store.find(too_old) is not None

    newest = keep_analysis(store, snapshot_of("new.csv"), now=NOW)

    assert store.find(too_old) is None
    assert store.find(just_in_time) is not None
    assert store.find(newest) is not None


@pytest.fixture
def frequent_thread_switches() -> Iterator[None]:
    """Make threads interrupt each other far more often, so that unsafe code fails every time."""
    normal = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    yield
    sys.setswitchinterval(normal)


@pytest.mark.usefixtures("frequent_thread_switches")
def test_nothing_is_lost_when_many_requests_run_at_once(store: SnapshotStore) -> None:
    def upload_and_read(number: int) -> bool:
        snapshot = snapshot_of(f"{number}.csv")
        return store.find(keep_analysis(store, snapshot, now=NOW)) == snapshot

    with ThreadPoolExecutor(max_workers=20) as threads:
        assert all(threads.map(upload_and_read, range(400)))


# Only the in-memory version has a size limit. A database has its own.


def test_memory_makes_room_by_removing_the_oldest_analyses() -> None:
    size_of_one = len(json.dumps(snapshot_of("a.csv").to_dict(), ensure_ascii=False).encode())
    store = InMemorySnapshotStore(max_bytes=size_of_one * 3)

    for analysis_id in ("a", "b", "c", "d"):
        store.save(analysis_id, snapshot_of(f"{analysis_id}.csv"), created_at=NOW)

    assert store.find("a") is None
    assert [store.find(kept) is not None for kept in ("b", "c", "d")] == [True, True, True]


def test_memory_always_keeps_the_newest_analysis() -> None:
    # Otherwise an uploader would get an ID that never works.
    store = InMemorySnapshotStore(max_bytes=1)

    store.save("first", snapshot_of("first.csv"), created_at=NOW)
    store.save("second", snapshot_of("second.csv"), created_at=NOW)

    assert store.find("first") is None
    assert store.find("second") is not None
