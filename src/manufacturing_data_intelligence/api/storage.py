"""Where Analyses are kept between requests, and for how long."""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from threading import Lock
from time import monotonic
from typing import Protocol
from uuid import UUID, uuid4

import mssql_python
from pydantic import SecretStr

from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot

MAX_AGE = timedelta(days=7)
MAX_BYTES_IN_MEMORY = 100 * 1024 * 1024

# The free database pauses when nobody uses it. The first attempt to connect wakes it up but fails,
# and it is usually ready within a minute. These are 7 attempts with 6 waits of 10 seconds. The
# driver only repeats an attempt after an error that can go away, so not after a wrong password.
WAKE_UP = mssql_python.RetryPolicy(max_attempts=7, backoff="fixed", base_delay=10, jitter=False)
SECONDS_WITHOUT_WAITING = 60

# Limits for one attempt and one statement. The hosting platform ends a request after 240 seconds.
CONNECT_SECONDS = 10
STATEMENT_SECONDS = 30

logger = logging.getLogger(__name__)


class StorageUnavailableError(Exception):
    """Analyses can't be saved or read right now. The reason is only logged."""


class SnapshotStore(Protocol):
    """Several requests use one store at the same time, so every method must allow that.

    Every method raises `StorageUnavailableError` when the place it uses can't be reached.
    """

    def save(self, analysis_id: UUID, snapshot: PlantSnapshot, created_at: datetime) -> None: ...

    def find(self, analysis_id: UUID) -> PlantSnapshot | None: ...

    def list_all(self) -> dict[UUID, BatchMetadata]:
        """Return where every Analysis comes from, with the newest first."""
        ...

    def delete_created_before(self, moment: datetime) -> None: ...


def keep_analysis(store: SnapshotStore, snapshot: PlantSnapshot, now: datetime) -> UUID:
    """Save a new Analysis, remove the ones that are too old, and return the new ID.

    There is no other clean-up, so an old Analysis stays until somebody creates a new one.
    """
    # A version 4 is random, so nobody can work out one ID from another.
    analysis_id = uuid4()
    # Delete first. If that fails, nothing is saved that the uploader never gets an ID for.
    store.delete_created_before(now - MAX_AGE)
    store.save(analysis_id, snapshot, created_at=now)
    return analysis_id


@dataclass(frozen=True)
class _SavedAnalysis:
    created_at: datetime
    metadata: BatchMetadata
    snapshot_json: bytes


class InMemorySnapshotStore:
    """Lets the API run without a database. Everything is lost when it stops.

    It keeps JSON, like the database does, because the size of JSON is easy to limit.
    """

    def __init__(self, max_bytes: int = MAX_BYTES_IN_MEMORY) -> None:
        self._max_bytes = max_bytes
        # A dict remembers the order in which Analyses were added, so the first is the oldest.
        self._saved: dict[UUID, _SavedAnalysis] = {}
        self._lock = Lock()

    def save(self, analysis_id: UUID, snapshot: PlantSnapshot, created_at: datetime) -> None:
        snapshot_json = json.dumps(snapshot.to_dict()).encode("ascii")
        with self._lock:
            self._saved[analysis_id] = _SavedAnalysis(created_at, snapshot.metadata, snapshot_json)
            self._make_room()

    def find(self, analysis_id: UUID) -> PlantSnapshot | None:
        with self._lock:
            saved = self._saved.get(analysis_id)
        return None if saved is None else PlantSnapshot.from_dict(json.loads(saved.snapshot_json))

    def list_all(self) -> dict[UUID, BatchMetadata]:
        with self._lock:
            newest_first = sorted(
                self._saved.items(), key=lambda item: item[1].created_at, reverse=True
            )
        return {
            analysis_id: replace(saved.metadata, generated_at=saved.created_at)
            for analysis_id, saved in newest_first
        }

    def delete_created_before(self, moment: datetime) -> None:
        with self._lock:
            self._saved = {
                analysis_id: saved
                for analysis_id, saved in self._saved.items()
                if saved.created_at >= moment
            }

    def _make_room(self) -> None:
        """Remove the oldest Analyses, but never the new one: its uploader is about to use it."""
        size = sum(len(saved.snapshot_json) for saved in self._saved.values())
        while size > self._max_bytes and len(self._saved) > 1:
            oldest = next(iter(self._saved))
            size -= len(self._saved.pop(oldest).snapshot_json)


class SqlSnapshotStore:
    """Keeps Analyses in a SQL database, so that they survive a restart and every copy sees them.

    The table is created by hand with the script in `infra/sql`. The API may only add, read and
    delete rows.
    """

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
