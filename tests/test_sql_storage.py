"""What only the SQL version does: its scripts, its permissions, and a database that is away."""

from datetime import UTC, datetime

import mssql_python
import pytest

from manufacturing_data_intelligence.api.sql_storage import SqlSnapshotStore
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot
from temporary_database import TemporaryDatabase

pytestmark = pytest.mark.sql

NOW = datetime(2026, 1, 31, 12, 0, tzinfo=UTC)
SNAPSHOT = PlantSnapshot(BatchMetadata("production.csv", NOW))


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
