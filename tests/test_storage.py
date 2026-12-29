"""What every kind of storage must do. The tests run against each one in the `store` fixture."""

import json
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import UUID, uuid4

import pytest

from csv_header import HEADER
from manufacturing_data_intelligence.api.storage import (
    InMemorySnapshotStore,
    SnapshotStore,
    keep_analysis,
)
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot

NOW = datetime(2026, 1, 31, 12, 0, tzinfo=UTC)
FIRST = UUID("3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63")
SECOND = UUID("8d2e6b17-05fa-4c39-b8e4-71a9d0c35f26")
OTHER = UUID("c94f1e80-6a3b-4d72-9f05-2e8b7a61d4c3")


@pytest.fixture(params=["memory", pytest.param("sql", marks=pytest.mark.sql)])
def store(request: pytest.FixtureRequest) -> SnapshotStore:
    if request.param == "memory":
        return InMemorySnapshotStore()
    sql_store: SnapshotStore = request.getfixturevalue("sql_store")
    return sql_store


def snapshot_of(file_name: str) -> PlantSnapshot:
    """Build a Plant Snapshot with a valid record, an Invalid Row and text that is not English."""
    rows = [
        "2026-01-01 08:00:00,Máquina 1,製品,10.1,Completed,0,40",
        "2026-01-01 08:01:00,Máquina 1,製品,-5,Completed,0,",
    ]
    content = "\n".join([HEADER, *rows]).encode("utf-8")
    return analyze_file(BytesIO(content), file_name, NOW)


def test_saved_analysis_is_found_unchanged(store: SnapshotStore) -> None:
    store.save(FIRST, snapshot_of("first.csv"), created_at=NOW)
    store.save(SECOND, snapshot_of("second.csv"), created_at=NOW)

    assert store.find(FIRST) == snapshot_of("first.csv")
    assert store.find(SECOND) == snapshot_of("second.csv")


def test_unknown_id_is_not_found(store: SnapshotStore) -> None:
    store.save(FIRST, snapshot_of("first.csv"), created_at=NOW)

    assert store.find(OTHER) is None


def test_analyses_are_listed_with_the_newest_first(store: SnapshotStore) -> None:
    assert store.list_all() == {}
    store.save(FIRST, snapshot_of("old.csv"), created_at=NOW - timedelta(hours=1))
    store.save(SECOND, snapshot_of("🏭.csv"), created_at=NOW)

    listed = store.list_all()

    assert list(listed.items()) == [
        (SECOND, BatchMetadata("🏭.csv", NOW)),
        (FIRST, BatchMetadata("old.csv", NOW - timedelta(hours=1))),
    ]


@pytest.mark.parametrize(
    "text",
    [
        "'); DROP TABLE dbo.analysis_snapshots; --",
        '100% %(id)s ? {0} \\ "',
        "Prensa n.º 1, 冲压机 🏭",
        "line\nbreak\ttab\x00nothing",
    ],
)
def test_any_text_is_kept_as_it_is(store: SnapshotStore, text: str) -> None:
    record = {
        "Timestamp": "2026-01-01 08:00:00",
        "Machine ID": f"M {text}",
        "Product ID": f"P {text}",
        "Cycle Time": text,
        "Production Status": "Completed",
        "Defect Count": 0,
        "Temperature": 40,
    }
    records = [record, {**record, "Cycle Time": 10.0}]
    snapshot = analyze_file(BytesIO(json.dumps(records).encode()), "a.json", NOW)
    assert snapshot.invalid_rows[0].errors[-1].raw_value == text

    store.save(FIRST, snapshot, created_at=NOW)

    assert store.find(FIRST) == snapshot


@pytest.mark.parametrize("file_name", ["%(id)s '; --.csv", "é" * 251 + ".csv", "🏭" * 251 + ".csv"])
def test_any_file_name_an_upload_may_have_is_kept(store: SnapshotStore, file_name: str) -> None:
    store.save(FIRST, snapshot_of(file_name), created_at=NOW)

    found = store.find(FIRST)

    assert found is not None
    assert found.metadata.source_file == file_name


def test_large_analysis_is_kept_whole(store: SnapshotStore) -> None:
    # As many errors as an upload may have, each with a long value: about 14 MB of JSON.
    rows = [f"2026-01-01 08:00:00,M,P,{'x' * 500}{n},Completed,0,40" for n in range(20_000)]
    content = "\n".join([HEADER, *rows]).encode()
    snapshot = analyze_file(BytesIO(content), "large.csv", NOW)
    assert len(json.dumps(snapshot.to_dict())) > 10_000_000

    store.save(FIRST, snapshot, created_at=NOW)

    assert store.find(FIRST) == snapshot


def test_each_analysis_gets_its_own_id(store: SnapshotStore) -> None:
    ids = [keep_analysis(store, snapshot_of(f"{n}.csv"), now=NOW) for n in range(20)]

    assert len(set(ids)) == 20
    # A version 4 has 122 random bits, too many to guess.
    assert all(analysis_id.version == 4 for analysis_id in ids)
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

    # Mistakes in the in-memory version only show up after many uploads. SQL is much slower.
    uploads = 400 if isinstance(store, InMemorySnapshotStore) else 40
    with ThreadPoolExecutor(max_workers=20) as threads:
        assert all(threads.map(upload_and_read, range(uploads)))


# Only the in-memory version has a size limit. A database has its own.


def test_memory_makes_room_by_removing_the_oldest_analyses() -> None:
    size_of_one = len(json.dumps(snapshot_of("a.csv").to_dict()))
    store = InMemorySnapshotStore(max_bytes=size_of_one * 3)

    ids = [uuid4() for _ in range(4)]
    for analysis_id in ids:
        store.save(analysis_id, snapshot_of("a.csv"), created_at=NOW)

    assert [store.find(analysis_id) is not None for analysis_id in ids] == [False, True, True, True]


def test_memory_always_keeps_the_newest_analysis() -> None:
    # Otherwise an uploader would get an ID that never works.
    store = InMemorySnapshotStore(max_bytes=1)

    store.save(FIRST, snapshot_of("first.csv"), created_at=NOW)
    store.save(SECOND, snapshot_of("second.csv"), created_at=NOW)

    assert store.find(FIRST) is None
    assert store.find(SECOND) is not None
