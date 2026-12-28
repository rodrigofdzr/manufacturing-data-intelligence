"""Keeps Analyses in a SQL database, so that they survive a restart and every copy sees them.

The table is created by hand with the script in `infra/sql`. The API may only add, read and delete
rows.
"""

import json
from datetime import datetime

import mssql_python
from pydantic import SecretStr

from manufacturing_data_intelligence.core.snapshot import PlantSnapshot


class SqlSnapshotStore:
    def __init__(self, connection_string: SecretStr) -> None:
        self._connection_string = connection_string
        # The driver would keep connections open to use them again, even after its own idle limit.
        # An open connection stops the free database from pausing, which uses up its free hours.
        mssql_python.pooling(enabled=False)

    def save(self, analysis_id: str, snapshot: PlantSnapshot, created_at: datetime) -> None:
        new_row = {
            "id": analysis_id,
            "created_at": created_at,
            "source_file": snapshot.metadata.source_file,
            "schema_version": snapshot.metadata.schema_version,
            # Plain ASCII: other characters become codes such as `\u00e9`, so none can get lost.
            "snapshot": json.dumps(snapshot.to_dict()),
        }
        with self._connect() as connection:
            connection.cursor().execute(
                "INSERT INTO dbo.analysis_snapshots"
                " (id, created_at, source_file, schema_version, snapshot) VALUES"
                " (%(id)s, %(created_at)s, %(source_file)s, %(schema_version)s, %(snapshot)s)",
                new_row,
            )

    def find(self, analysis_id: str) -> PlantSnapshot | None:
        with self._connect() as connection:
            row = (
                connection.cursor()
                .execute(
                    "SELECT snapshot FROM dbo.analysis_snapshots WHERE id = %(id)s",
                    {"id": analysis_id},
                )
                .fetchone()
            )
        return None if row is None else PlantSnapshot.from_dict(json.loads(row[0]))

    def delete_created_before(self, moment: datetime) -> None:
        with self._connect() as connection:
            connection.cursor().execute(
                "DELETE FROM dbo.analysis_snapshots WHERE created_at < %(moment)s",
                {"moment": moment},
            )

    def _connect(self) -> mssql_python.Connection:
        """Open a connection. Its `with` block commits at the end, or undoes everything."""
        return mssql_python.connect(self._connection_string.get_secret_value())
