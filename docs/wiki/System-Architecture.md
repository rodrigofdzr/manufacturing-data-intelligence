# System Architecture

The diagrams follow the [C4 model](https://c4model.com/), which describes a system in levels, from the outside in. Each level adds detail to one box of the level before. The last diagram is a UML sequence diagram, because C4 shows the parts but not the order of the steps in detail.

## Level 1: System context

Who uses the system, and what is around it.

![System context: a production analyst sends files and reads figures, and other programs request figures as JSON.](images/context.svg)

## Level 2: Containers

A container in C4 is a part that runs or stores data on its own. It is not necessarily a Docker container.

![Containers: the command line, the web page, the API, the result files and the database.](images/containers.svg)

- **Command line.** Analyzes one file on your computer and saves two result files. It needs no network.
- **Web page.** Static files on GitHub Pages. The sample results are published with it, so the sample works even when the API is asleep.
- **API.** Analyzes uploads and answers with their figures. It keeps nothing between requests, so any copy of it can answer any request.
- **Database.** Keeps each uploaded Analysis as one row.

## Level 3: Components of the API

![Components: the endpoints use the snapshot store and the core. The core has ingestion, readers, validation, the Plant Snapshot, metrics and the Results Report.](images/components.svg)

The core is a Python package that uses only the standard library. The command line uses the same core, so both always give the same figures. Dependencies go one way: the API and the command know the core, and the core knows neither of them.

The core works in two steps:

1. **Count, while the file is read.** Every valid record adds to the counts in a Plant Snapshot. Every Invalid Row is listed with its errors.
2. **Calculate, when figures are needed.** Small functions derive each figure from the counts. They never change the snapshot.

## What happens when a file is uploaded

![Sequence: the page uploads a file, the API analyzes it and saves the snapshot, and the page then reads the summary.](images/upload-sequence.svg)

- Old Analyses are deleted before the new one is saved. If that fails, nothing is saved, so nobody gets an ID that doesn't work.
- Uploads are analyzed one at a time in each copy of the API, because one large file can use most of its memory. Other requests are still answered.

## Cost of an analysis

| Step | Time | Memory |
| --- | --- | --- |
| Read and count | O(records) | O(machines × products) counts, plus one small key per valid record and the Invalid Rows |
| Save the snapshot | O(machines × products + Invalid Rows), plus sorting the IDs | The same |
| Calculate the figures | O(machines × products), plus sorting the IDs | The same |

A CSV file is read row by row. The text of a JSON file is loaded whole, but its records are read one at a time.

## Main decisions

| Decision | Reason |
| --- | --- |
| [Save counts, calculate later](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0001-counters-first-metrics-on-read.md) | A figure can't disagree with the counts behind it. |
| [Machines are the center of the model](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0002-machine-as-aggregate-root.md) | Every record comes from a Machine. |
| [Production Count means Good Parts](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0003-production-count-means-good-parts.md) | Defective Parts are not production. |
| [One error excludes the whole row](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0004-exclude-invalid-rows-entirely.md) | Every production figure covers the same records. |
| [No time or temperature in the snapshot](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0005-no-time-dimension.md) | It keeps the snapshot small. |
| [Uploads are kept in Azure SQL](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0006-azure-sql-for-analyses.md) | Every copy of the API can read every Analysis. |
| [One report format](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr/0007-one-report-format.md) | The page shows files and API answers in the same way. |
