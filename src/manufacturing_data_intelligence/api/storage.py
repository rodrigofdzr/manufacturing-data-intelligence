"""Where Analyses are kept between requests, and for how long."""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Lock
from typing import Protocol
from uuid import UUID, uuid4

from manufacturing_data_intelligence.core.snapshot import PlantSnapshot

MAX_AGE = timedelta(days=7)
MAX_BYTES_IN_MEMORY = 100 * 1024 * 1024


class StorageUnavailableError(Exception):
    """Analyses can't be saved or read right now. The reason is only logged."""


class SnapshotStore(Protocol):
    """Several requests use one store at the same time, so every method must allow that.

    Every method raises `StorageUnavailableError` when the place it uses can't be reached.
    """

    def save(self, analysis_id: UUID, snapshot: PlantSnapshot, created_at: datetime) -> None: ...

    def find(self, analysis_id: UUID) -> PlantSnapshot | None: ...

    def delete_created_before(self, moment: datetime) -> None: ...


def keep_analysis(store: SnapshotStore, snapshot: PlantSnapshot, now: datetime) -> UUID:
    """Save a new Analysis, remove the ones that are too old, and return the new ID.

    There is no other clean-up, so an old Analysis stays until somebody creates a new one.
    """
    # The ID is all that protects an Analysis, so it has to be impossible to guess. A version 4 is
    # random. A version 7 has fewer random bits and shows when it was made.
    analysis_id = uuid4()
    # Delete first. If that fails, nothing is saved that the uploader never gets an ID for.
    store.delete_created_before(now - MAX_AGE)
    store.save(analysis_id, snapshot, created_at=now)
    return analysis_id


@dataclass(frozen=True)
class _SavedAnalysis:
    created_at: datetime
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
            self._saved[analysis_id] = _SavedAnalysis(created_at, snapshot_json)
            self._make_room()

    def find(self, analysis_id: UUID) -> PlantSnapshot | None:
        with self._lock:
            saved = self._saved.get(analysis_id)
        return None if saved is None else PlantSnapshot.from_dict(json.loads(saved.snapshot_json))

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
