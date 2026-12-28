# Save counters first, calculate metrics on read

Ingestion only adds to counters (`+= 1`, `+= value`) and saves them as a Plant Snapshot. Averages, percentages and per-product totals are calculated later by pure functions that read the snapshot. This way a figure can't disagree with the counts behind it, and most new metrics don't need the source file again.

## Consequences

- Average Cycle Time is stored as a sum and a count. Averaging the machines' averages would give the wrong plant figure when machines run different numbers of cycles.
- The snapshot takes O(machines × products) space at best, plus the Invalid Rows at worst. Production metrics take O(machines × products) time.
- Ingestion also holds one small key per valid row to detect duplicates, so its memory grows with the file.
- CSV files are streamed. The text of a JSON file is loaded whole, because the standard library can't stream JSON, but its records are read one at a time. All of them together can take forty times the size of the file.
- Snapshots can't be safely added together: a duplicate that spans two files would be counted twice.
