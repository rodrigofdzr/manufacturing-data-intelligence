"""What only the SQL version does: its scripts, its permissions, and a database that is away."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from time import monotonic, sleep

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
    sql_store.save("first", SNAPSHOT, created_at=NOW)

    database.create_table()
    database.grant_access()

    assert sql_store.find("first") == SNAPSHOT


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
        for address in ("/health", "/docs", f"{ANALYSES}/sample/metadata"):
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
        store.find("first")

    with pytest.raises(StorageUnavailableError):
        store.find("first")
    attempts_when_away = database_proxy.attempts
    database_proxy.lets_through = True

    assert attempts_when_away == 3 + 1
    assert store.find("first") is None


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
