# Keep uploaded analyses in Azure SQL, one snapshot per row

The API keeps no state of its own, so any copy of it can serve any Analysis. Snapshots live in Azure SQL behind a small `SnapshotStore` interface. Each is one JSON document in one row, because a snapshot is always written and read whole and the core calculates the metrics.

## Considered options

- **Files inside the container:** simplest, but lost on restart and not shared between copies.
- **A mounted file share:** shared and durable, but needs another resource and an access key.
- **Machine and product tables:** allow queries across analyses, which nothing needs yet.

## Consequences

- The design scales out, but the current database is a free single-core tier that pauses when idle. The first upload after a pause is slow.
- Files are analyzed during the upload request. Much larger files would need a queue and background workers.
- The built-in sample is served from the application itself and never needs the database.
