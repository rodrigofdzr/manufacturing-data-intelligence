# Use one format for the report file and the API's report

The command line's results file and the API's whole Results Report, at `/api/v1/analyses/{analysis_id}`, have the same structure. Whoever learns one can read the other, and a test checks that both are identical for the sample. The project page is built from the same report, so it never calculates metrics itself. The cost is that a change to the format affects all three.

`/api/v1/summary/{analysis_id}` is a shorter version of the report, with only its `metadata`, `metrics` and `parts`.
