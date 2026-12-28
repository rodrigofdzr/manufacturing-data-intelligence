# Give Analyses random UUIDs and short addresses

Every Analysis gets a random UUID (version 4) as its ID, stored as `uniqueidentifier`. The ID is all that protects an Analysis, so it must be impossible to guess. The one exception is `sample`, the built-in Analysis that everyone may read.

Every section has a short address, `/api/v1/<section>/{analysis_id}`, such as `/api/v1/metrics/sample`. These replaced the addresses nested under `/api/v1/analyses/{analysis_id}` within `v1`, without aliases.

## Considered options

- **UUID version 7:** sorts by creation time, but shows that time to anyone with the ID and has fewer random bits.

## Consequences

- The old addresses stopped working, so programs that used them had to change.
- An existing database needs a migration by hand, with `infra/sql/change_analysis_ids_to_uuid.sql`.
- Machine and Product IDs may contain slashes, so a few are ambiguous. Machine `A/products/B` is read as Product `B` on Machine `A`. Such records still count in the lists and in the whole Results Report.
