"""Keeps Analyses in a SQL database, so that they survive a restart and every copy sees them.

The table is created by hand with the script in `infra/sql`. The API may only add, read and delete
rows.
"""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from time import monotonic
from uuid import UUID

import mssql_python
from pydantic import SecretStr

from manufacturing_data_intelligence.api.storage import StorageUnavailableError
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot

# The free database pauses when nobody uses it. The first attempt to connect wakes it up but fails,
# and it is usually ready within a minute. These are 7 attempts with 6 waits of 10 seconds. The
# driver only repeats an attempt after an error that can go away, so not after a wrong password.
WAKE_UP = mssql_python.RetryPolicy(max_attempts=7, backoff="fixed", base_delay=10, jitter=False)
SECONDS_WITHOUT_WAITING = 60

# Limits for one attempt and one statement. The hosting platform ends a request after 240 seconds.
CONNECT_SECONDS = 10
STATEMENT_SECONDS = 30

logger = logging.getLogger(__name__)


class SqlSnapshotStore:
    def __init__(
        self, connection_string: SecretStr, wake_up: mssql_python.RetryPolicy = WAKE_UP
    ) -> None:
        self._connection_string = connection_string
        self._wake_up = wake_up
        self._do_not_wait_until = 0.0
        # The driver would keep connections open to use them again, even after its own idle limit.
        # An open connection stops the free database from pausing, which uses up its free hours.
        mssql_python.pooling(enabled=False)

    def save(self, analysis_id: UUID, snapshot: PlantSnapshot, created_at: datetime) -> None:
        new_row = {
            "id": analysis_id,
            "created_at": created_at,
            "source_file": snapshot.metadata.source_file,
            "schema_version": snapshot.metadata.schema_version,
            # Plain ASCII: other characters become codes such as `\u00e9`, so none can get lost.
            "snapshot": json.dumps(snapshot.to_dict()),
        }
        with self._database() as cursor:
            cursor.execute(
                "INSERT INTO dbo.analysis_snapshots"
                " (id, created_at, source_file, schema_version, snapshot) VALUES"
                " (%(id)s, %(created_at)s, %(source_file)s, %(schema_version)s, %(snapshot)s)",
                new_row,
            )

    def find(self, analysis_id: UUID) -> PlantSnapshot | None:
        with self._database() as cursor:
            # As bytes, because the driver needs four times the size of a text to fetch it.
            cursor.execute(
                "SELECT CAST(snapshot AS varbinary(max)) FROM dbo.analysis_snapshots"
                " WHERE id = %(id)s",
                {"id": analysis_id},
            )
            row = cursor.fetchone()
        return None if row is None else PlantSnapshot.from_dict(json.loads(row[0]))

    def list_all(self) -> dict[UUID, BatchMetadata]:
        with self._database() as cursor:
            # These columns repeat what the snapshots say, so the large snapshots aren't read.
            cursor.execute(
                "SELECT id, source_file, created_at, schema_version FROM dbo.analysis_snapshots"
                " ORDER BY created_at DESC"
            )
            rows = cursor.fetchall()
        return {
            analysis_id: BatchMetadata(source_file, created_at, schema_version)
            for analysis_id, source_file, created_at, schema_version in rows
        }

    def delete_created_before(self, moment: datetime) -> None:
        with self._database() as cursor:
            cursor.execute(
                "DELETE FROM dbo.analysis_snapshots WHERE created_at < %(moment)s",
                {"moment": moment},
            )

    @contextmanager
    def _database(self) -> Iterator[mssql_python.Cursor]:
        """Connect, and save the changes at the end of the `with` block. An error undoes them."""
        try:
            with self._connect() as connection:
                connection.timeout = STATEMENT_SECONDS
                yield connection.cursor()
        # The driver has no common type for all its errors.
        except Exception as error:
            # Its messages can repeat parts of the connection string, so only log the codes.
            logger.warning(
                "The database can't be used: %s, SQLSTATE %s, error number %s",
                type(error).__name__,
                getattr(error, "sqlstate", None),
                getattr(error, "native_error", None),
            )
            raise StorageUnavailableError from None

    def _connect(self) -> mssql_python.Connection:
        """Connect, and wait for a paused database to wake up.

        After waiting in vain, others try only once for a while. Uploads run one at a time, so
        without this, each one in the queue would add another minute for those behind it.
        """
        may_wait = monotonic() >= self._do_not_wait_until
        try:
            return mssql_python.connect(
                self._connection_string.get_secret_value(),
                timeout=CONNECT_SECONDS,
                retry_policy=self._wake_up if may_wait else None,
            )
        except Exception:
            if may_wait:
                self._do_not_wait_until = monotonic() + SECONDS_WITHOUT_WAITING
            raise
