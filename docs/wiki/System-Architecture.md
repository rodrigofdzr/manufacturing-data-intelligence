The diagrams follow the [C4 model](https://c4model.com/), which describes a system in levels, from the outside in. Each level adds detail to one box of the level before. The last diagram is a UML sequence diagram, because C4 shows the parts but not the order of the steps in detail.

## Level 1: System context

Who uses the system, and what is around it.

![System context: a production analyst sends files and reads figures, and other programs do the same, with the figures as JSON.](images/context.svg)

## Level 2: Containers

A container in C4 is a part that runs or stores data on its own. It is not necessarily a Docker container.

![Containers: the command line, the API, the web page, the result files and the database.](images/containers.svg)

- **Command line.** Analyzes one file on your computer and saves two result files. It needs no network.
- **Web page.** Explains how the project works, and shows the figures of the sample or of an uploaded file. It is static files on GitHub Pages, built from the source code, the sample and a diagram of this wiki. Only an upload needs the API.
- **API.** Analyzes uploads and answers with their figures. It keeps nothing between requests, so any copy of it can answer any request.
- **Database.** Keeps each uploaded Analysis as one row.

## Level 3: Components of the API

![Components: the endpoints use the snapshot store and the core. The core has ingestion, readers, validation, the Plant Snapshot, metrics and the Results Report.](images/components.svg)

The upload endpoint also asks for the Results Report, so its answer already has the figures.

The core is a Python package that uses only the standard library. The command line uses the same core, so both always give the same figures. Dependencies go one way: the API and the command know the core, and the core knows neither of them.

The core works in two steps:

1. **Count, while the file is read.** Every valid record adds to the counts in a Plant Snapshot. Every Invalid Row is listed with its errors.
2. **Calculate, when figures are needed.** Small functions derive each figure from the counts. They never change the snapshot.

## What happens when a file is uploaded

![Sequence: the page uploads a file, the API analyzes it, saves the snapshot and answers with the figures, and the page shows them.](images/upload-sequence.svg)

- Old Analyses are deleted before the new one is saved. If that fails, nothing is saved, so nobody gets an ID that doesn't work.
- Uploads are analyzed one at a time in each copy of the API, because one large file can use most of its memory. Other requests are still answered.
- At most two saved Analyses are looked up or listed at the same time in each copy, for the same reason. The sample and `/health` don't wait for them.

## Cost of an analysis

| Step | Time | Memory |
| --- | --- | --- |
| Read and count | O(records) | O(machines × products) counts, plus one small key per valid record and the Invalid Rows |
| Save the snapshot | O(machines × products + Invalid Rows), plus sorting the IDs | The same |
| Calculate the figures | O(machines × products), plus sorting the IDs | The same |

A CSV file is read row by row. The text of a JSON file is loaded whole, but its records are read one at a time.

## Architecture practices

| Practice | Where it is used | What it gives |
| --- | --- | --- |
| Domain-Driven Design | The [Domain Model](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/Domain-Model) | The code uses the same words and rules as the factory. |
| Layers with one-way dependencies | `api/` and `cli.py` use `core/`, never the other way | The core can be tested and used without the API. A test fails if it imports anything outside the standard library. |
| Repository pattern | [`SnapshotStore`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/src/manufacturing_data_intelligence/api/storage.py), with one version for Azure SQL and one for memory | The endpoints don't know where Analyses are kept, so the API also runs without a database. |
| Dependency injection | The API receives its store and settings from outside | Tests can use a different store without changing any code. |
| Pure functions | The metrics | The same snapshot always gives the same figures. |
| Streaming | The readers pass on one row at a time | The rows of a file are never all kept as records in memory. |
| Stateless service | The API keeps uploaded Analyses only in the database | Copies can be added or removed at any time. |
| Settings from the environment | [`settings.py`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/src/manufacturing_data_intelligence/api/settings.py) | The same container image runs on any computer or in Azure. |
| API described with OpenAPI | `/openapi.json`, generated from the code | The documentation follows the code, and other tools can read it. |
| Infrastructure as code | [`infra/main.bicep`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/infra/main.bicep) | The API's hosting can be reviewed and repeated. |
| Continuous integration and delivery | [`ci.yml`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/.github/workflows/ci.yml) checks a change, and [`cd.yml`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/.github/workflows/cd.yml) releases it | Nothing is published unless every check passes. |
| Access without passwords | The API and the pipeline sign in to Azure with their own identities | There is no database or Azure password to store or leak. |
| Architecture decision records | [`docs/adr/`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/docs/adr) | Each important decision is written down with its reason. |

The reasons behind the design are in [Design Decisions](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/Design-Decisions).
