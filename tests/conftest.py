"""Set-up shared by several test files."""

import os
from collections.abc import Iterator

import pytest

from manufacturing_data_intelligence.api.sql_storage import SqlSnapshotStore
from temporary_database import DatabaseProxy, TemporaryDatabase

TEST_SERVER = "TEST_SQL_SERVER"


@pytest.fixture(autouse=True)
def no_real_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the tests away from a database that a local `.env` file may point to."""
    monkeypatch.setenv("DATABASE_CONNECTION_STRING", "")


@pytest.fixture(scope="session")
def database() -> Iterator[TemporaryDatabase]:
    server = os.environ.get(TEST_SERVER)
    if not server:
        reason = f"needs a SQL Server: set {TEST_SERVER} to its connection string"
        # GitHub sets CI. A skipped test there would look like a passed one.
        if os.environ.get("CI"):
            pytest.fail(reason)
        pytest.skip(reason)
    database = TemporaryDatabase(server)
    yield database
    database.drop()


@pytest.fixture
def sql_store(database: TemporaryDatabase) -> SqlSnapshotStore:
    """Return an empty store that signs in as the API would, with only the API's permissions."""
    database.create_table()
    database.grant_access()
    database.run("DELETE FROM dbo.analysis_snapshots")
    return SqlSnapshotStore(database.api_connection_string)


@pytest.fixture
def database_proxy(
    database: TemporaryDatabase, sql_store: SqlSnapshotStore
) -> Iterator[DatabaseProxy]:
    """Return a proxy that lets nobody through yet to a database that is ready to use."""
    database_proxy = DatabaseProxy(database.server)
    yield database_proxy
    database_proxy.shutdown()
    database_proxy.server_close()
