"""What only the SQL version does: its scripts, its permissions, and a database that is away."""

import json
import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from time import monotonic, sleep
from uuid import UUID

import mssql_python
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from manufacturing_data_intelligence.api.app import create_app
from manufacturing_data_intelligence.api.settings import Settings
from manufacturing_data_intelligence.api.sql_storage import SqlSnapshotStore
from manufacturing_data_intelligence.api.storage import StorageUnavailableError, keep_analysis
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot
from temporary_database import DatabaseProxy, TemporaryDatabase

pytestmark = pytest.mark.sql

NOW = datetime(2026, 1, 31, 12, 0, tzinfo=UTC)
FIRST = UUID("3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63")
SNAPSHOT = PlantSnapshot(BatchMetadata("production.csv", NOW))
ANALYSES = "/api/v1/analyses"
UPLOAD = {"file": ("a.json", b"[]")}


@pytest.mark.usefixtures("sql_store")
def test_analysis_from_one_copy_of_the_api_can_be_read_from_another(
    database: TemporaryDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection_string = database.api_connection_string.get_secret_value()
    monkeypatch.setenv("DATABASE_CONNECTION_STRING", connection_string)

    created = TestClient(create_app()).post(ANALYSES, files=UPLOAD)

    assert created.status_code == 201
    assert TestClient(create_app()).get(created.headers["location"]).status_code == 200


def test_scripts_can_run_again_without_losing_anything(
    database: TemporaryDatabase, sql_store: SqlSnapshotStore
) -> None:
    sql_store.save(FIRST, SNAPSHOT, created_at=NOW)

    database.create_table()
    database.grant_access()

    assert sql_store.find(FIRST) == SNAPSHOT


def test_scripts_leave_existing_tables_alone(database: TemporaryDatabase) -> None:
    database.run("DROP TABLE IF EXISTS dbo.analysis_snapshots, dbo.existing")
    database.run("CREATE TABLE dbo.existing (id int PRIMARY KEY, note nvarchar(20))")
    database.run("INSERT INTO dbo.existing VALUES (1, N'keep me')")
    tables = "SELECT name, modify_date FROM sys.tables ORDER BY name"
    before = database.run(tables)

    database.create_table()
    database.grant_access()

    after = database.run(tables)
    assert [row for row in after if row[0] != "analysis_snapshots"] == before
    assert len(after) == len(before) + 1
    assert database.run("SELECT * FROM dbo.existing") == [(1, "keep me")]


# How the table was first created. Its IDs were 32 random digits, so these two aren't version 4.
OLD_TABLE = """
CREATE TABLE dbo.analysis_snapshots (
    id nvarchar(32) COLLATE Latin1_General_100_BIN2 NOT NULL,
    created_at datetimeoffset(0) NOT NULL,
    source_file nvarchar(510) NOT NULL,
    schema_version nvarchar(20) NOT NULL,
    snapshot varchar(max) COLLATE Latin1_General_100_BIN2_UTF8 NOT NULL,
    CONSTRAINT pk_analysis_snapshots PRIMARY KEY NONCLUSTERED (id),
    INDEX ix_analysis_snapshots_created_at CLUSTERED (created_at)
)
"""
OLD_IDS = ["0b5e8d2194c7e3fa06d851a2b7c9e4f0", "f7a3c61e58b09d24713ecb40a59f826d"]


@pytest.fixture
def old_table(database: TemporaryDatabase) -> Iterator[None]:
    """Set up the table as it was before IDs were UUIDs, with an Analysis for each old ID."""
    database.run("DROP TABLE IF EXISTS dbo.analysis_snapshots")
    database.run(OLD_TABLE)
    database.grant_access()
    for old_id in OLD_IDS:
        snapshot = json.dumps(PlantSnapshot(BatchMetadata(f"{old_id}.csv", NOW)).to_dict())
        database.run(
            "INSERT INTO dbo.analysis_snapshots VALUES"
            f" (N'{old_id}', '{NOW.isoformat()}', N'{old_id}.csv', N'1.0', '{snapshot}')"
        )
    yield
    # The other tests create the table again, but only if there is none.
    database.run("DROP TABLE dbo.analysis_snapshots")


def api_client(database: TemporaryDatabase) -> TestClient:
    store = SqlSnapshotStore(database.api_connection_string)
    return TestClient(create_app(Settings(allowed_origins=[]), store))


@pytest.mark.usefixtures("old_table")
def test_old_analyses_can_be_read_under_the_same_id_after_the_change(
    database: TemporaryDatabase,
) -> None:
    database.change_ids()

    client = api_client(database)
    for old_id in OLD_IDS:
        for written in (old_id, str(UUID(old_id))):
            found = client.get(f"/api/v1/metadata/{written}")
            assert found.status_code == 200
            assert found.json()["source_file"] == f"{old_id}.csv"
    # An upload also adds and deletes rows, so the API still has all its permissions.
    assert client.post(ANALYSES, files=UPLOAD).status_code == 201


@pytest.mark.usefixtures("old_table")
def test_changed_table_is_the_same_as_a_new_one(database: TemporaryDatabase) -> None:
    columns = (
        "SELECT column_name, data_type, character_maximum_length, is_nullable, collation_name"
        " FROM information_schema.columns WHERE table_name = 'analysis_snapshots'"
        " ORDER BY ordinal_position"
    )
    indexes = (
        "SELECT i.name, i.type_desc, i.is_primary_key, COL_NAME(c.object_id, c.column_id)"
        " FROM sys.indexes i JOIN sys.index_columns c"
        " ON c.object_id = i.object_id AND c.index_id = i.index_id"
        " WHERE i.object_id = OBJECT_ID('dbo.analysis_snapshots')"
        " ORDER BY i.name, c.index_column_id"
    )
    database.change_ids()
    changed = database.run(columns), database.run(indexes)

    database.run("DROP TABLE dbo.analysis_snapshots")
    database.create_table()

    assert changed == (database.run(columns), database.run(indexes))
    assert changed[0][0][:2] == ("id", "uniqueidentifier")


@pytest.mark.usefixtures("old_table")
def test_changing_the_ids_again_does_nothing(database: TemporaryDatabase) -> None:
    database.run("DROP TABLE IF EXISTS dbo.existing")
    database.run("CREATE TABLE dbo.existing (id nvarchar(32) PRIMARY KEY)")
    database.run(f"INSERT INTO dbo.existing VALUES (N'{OLD_IDS[0]}')")
    others = "SELECT name, modify_date FROM sys.tables WHERE name <> 'analysis_snapshots'"
    table = "SELECT modify_date FROM sys.tables WHERE name = 'analysis_snapshots'"
    rows = "SELECT id, created_at, source_file, snapshot FROM dbo.analysis_snapshots ORDER BY id"
    others_before = database.run(others)

    database.change_ids()
    after_once = database.run(table), database.run(rows)
    database.change_ids()

    assert (database.run(table), database.run(rows)) == after_once
    assert len(after_once[1]) == len(OLD_IDS)
    assert database.run(others) == others_before
    assert database.run("SELECT id FROM dbo.existing") == [(OLD_IDS[0],)]


def test_changing_the_ids_without_a_table_does_nothing(database: TemporaryDatabase) -> None:
    database.run("DROP TABLE IF EXISTS dbo.analysis_snapshots")

    database.change_ids()

    assert database.run("SELECT OBJECT_ID('dbo.analysis_snapshots')") == [(None,)]


@pytest.mark.usefixtures("sql_store")
@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM dbo.other",
        "DELETE FROM dbo.other",
        "CREATE TABLE dbo.new (id int)",
        "ALTER TABLE dbo.analysis_snapshots ADD note int",
        "DROP TABLE dbo.analysis_snapshots",
        "UPDATE dbo.analysis_snapshots SET source_file = N'changed'",
    ],
)
def test_api_may_not_do_anything_it_does_not_need(
    database: TemporaryDatabase, statement: str
) -> None:
    database.run("DROP TABLE IF EXISTS dbo.other")
    database.run("CREATE TABLE dbo.other (id int)")

    with (
        pytest.raises(mssql_python.Error, match=r"permission|does not exist"),
        mssql_python.connect(database.api_connection_string.get_secret_value()) as connection,
    ):
        connection.cursor().execute(statement)


def retry(times: int, wait: float) -> mssql_python.RetryPolicy:
    return mssql_python.RetryPolicy(times, backoff="fixed", base_delay=wait, jitter=False)


def test_failed_save_gives_no_id_and_leaves_nothing_behind(
    database: TemporaryDatabase, sql_store: SqlSnapshotStore
) -> None:
    database.run(f"DENY INSERT ON dbo.analysis_snapshots TO {database.api_user}")

    with pytest.raises(StorageUnavailableError):
        keep_analysis(sql_store, SNAPSHOT, now=NOW)

    assert database.run("SELECT COUNT(*) FROM dbo.analysis_snapshots") == [(0,)]


def test_upload_waits_until_the_database_is_awake(
    database: TemporaryDatabase, database_proxy: DatabaseProxy
) -> None:
    store = SqlSnapshotStore(
        database_proxy.connection_string(database), wake_up=retry(20, wait=0.5)
    )
    client = TestClient(create_app(Settings(allowed_origins=[]), store))
    # `with` makes all requests share one event loop, as they do on a real server.
    with client, ThreadPoolExecutor() as threads:
        upload = threads.submit(client.post, ANALYSES, files=UPLOAD)
        while database_proxy.attempts < 2:
            sleep(0.05)

        # The driver is not written in Python. If it held on to Python's lock, these would stop.
        started = monotonic()
        for address in ("/health", "/docs", "/api/v1/metadata/sample"):
            assert client.get(address).status_code == 200
        assert monotonic() - started < 2
        assert not upload.done()

        database_proxy.lets_through = True
        created = upload.result(timeout=30)
        assert created.status_code == 201
        assert client.get(created.headers["location"]).status_code == 200


def test_database_that_stays_away_gives_503(
    database: TemporaryDatabase, database_proxy: DatabaseProxy
) -> None:
    store = SqlSnapshotStore(database_proxy.connection_string(database), wake_up=retry(3, wait=0))
    client = TestClient(create_app(Settings(allowed_origins=[]), store))

    response = client.post(ANALYSES, files=UPLOAD)

    assert response.status_code == 503
    assert response.json()["code"] == "storage_unavailable"
    assert database_proxy.attempts == 3


def test_others_do_not_wait_again_right_after_a_long_wait(
    database: TemporaryDatabase, database_proxy: DatabaseProxy
) -> None:
    store = SqlSnapshotStore(database_proxy.connection_string(database), wake_up=retry(3, wait=0))
    with pytest.raises(StorageUnavailableError):
        store.find(FIRST)

    with pytest.raises(StorageUnavailableError):
        store.find(FIRST)
    attempts_when_away = database_proxy.attempts
    database_proxy.lets_through = True

    assert attempts_when_away == 3 + 1
    assert store.find(FIRST) is None


@pytest.mark.parametrize(
    "connection_string",
    [
        # A password with a semicolon, which must be in braces. The driver repeats what follows it.
        "Server=127.0.0.1,1;UID=private-user;PWD=private;private-password",
        "Server=127.0.0.1,1;UID=private-user;PWD=private-password;private-word=1",
    ],
)
def test_nothing_from_the_connection_string_is_shown(
    connection_string: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    store = SqlSnapshotStore(SecretStr(connection_string))
    client = TestClient(create_app(Settings(allowed_origins=[]), store))

    response = client.post(ANALYSES, files=UPLOAD)

    assert response.status_code == 503
    assert "private" not in response.text
    assert "The database can't be used" in caplog.text
    assert "private" not in caplog.text
