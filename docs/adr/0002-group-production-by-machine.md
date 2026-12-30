# Group production by machine, with the Plant Snapshot as the aggregate root

Every record comes from a machine, so each Machine holds the counts for each Product it makes. The counts take O(machines × products) space instead of O(rows). Per-product figures are derived by adding up the machines. Storing totals for both would be quicker to read, but the two could drift apart.

The aggregate root is the Plant Snapshot. Ingestion only adds records through it, and the store saves and finds it whole. A Machine is an entity inside it, and is never saved or looked up on its own.

This record first called Machine the aggregate root. The code didn't change; the name was wrong for an object that is only reached through the snapshot.
