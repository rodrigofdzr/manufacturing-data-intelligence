Each decision has a short record in the repository, which is the full source. This page shows them side by side.

| # | Decision | Instead of | What it costs |
| --- | --- | --- | --- |
| [1](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0001-counters-first-metrics-on-read.md) | Save counts, calculate figures later | Saving finished averages and percentages | Snapshots can't be added together: a duplicate that spans two files would count twice |
| [2](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0002-group-production-by-machine.md) | Keep the counts in each Machine, inside one Plant Snapshot | Also saving totals by Product, which could drift apart | Product figures are added up on every read |
| [3](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0003-production-count-means-good-parts.md) | Production Count means Good Parts | Counting every part made | Readers who expect the wider meaning need Total Parts, so both are reported |
| [4](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0004-exclude-invalid-rows-entirely.md) | One error excludes the whole row | Using the row's valid fields | Some good values are lost |
| [5](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0005-no-time-dimension.md) | Leave time and temperature out of the snapshot | Keeping them for trends | Trends need a new format and the source files again |
| [6](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0006-azure-sql-for-analyses.md) | Keep each upload as one JSON document in Azure SQL | Files in the container, a file share, or Machine and Product tables | The free tier pauses, so the first upload after a pause is slow |
| [7](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0007-one-report-format.md) | One format for the results file and the API's whole report | A format for each | A change to the format affects the command, the API and the page |
| [8](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0008-random-ids-and-short-addresses.md) | Random UUIDs for Analyses, and short addresses | UUIDs that show their creation time, and addresses nested under each Analysis | Old addresses stopped working, an older database needed a migration by hand, a few IDs with slashes are ambiguous, and anyone can list all Analyses |

## Three examples

**Why save a sum and a count, not an average?** In the sample, averaging the eight Machines' averages gives 60.60. The right figure for the plant is 60.67, because the Machines ran different numbers of cycles. Decision 1 keeps `cycle_time_sum` and `cycle_time_count`, so the right one can always be calculated.

**Why are the counts grouped by Machine?** The counts take O(machines × products) space instead of O(records). A file with ten times more records from the same Machines and Products needs no more counts. Figures by Product regroup the same counts, so the two views can't disagree.

**Why leave out a whole row?** Row 667 of the sample is only wrong in its temperature, 145.0. Using its other fields would make each metric cover a different set of records. It is left out, and listed with its error.
