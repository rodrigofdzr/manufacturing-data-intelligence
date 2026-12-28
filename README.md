# Manufacturing Data Intelligence

Reads a CSV or JSON file of production records, checks every record, and reports production figures from the valid ones only. Each record it leaves out is listed with all the reasons.

You can use it in three ways:

- **[Web page](https://rodrigofdzr.github.io/manufacturing-data-intelligence/):** explore the sample or upload your own file, without installing anything.
- **[API](https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io/docs):** upload files and read their figures from other programs.
- **Command:** analyze files on your own computer.

The [wiki](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki) explains the architecture, the domain model and the API in more detail.

Words with capitals, such as Good Part, are defined in the [glossary](GLOSSARY.md).

## 1. Problem description

Production lines record what every machine does, but the raw files can't be trusted as they are. Some records have missing values, impossible numbers, unreadable dates or duplicates.

Someone who needs production figures then has to clean the file by hand. They can't easily show which records were left out or why, and they have to start again for the next file.

This project does that work the same way every time. It answers two questions:

- **What was produced?** Parts made, defects and Average Cycle Time, by Machine and by Product.
- **How far can the file be trusted?** The Error Rate, and every Invalid Row with its row number, its original values and its errors.

## 2. Solution architecture

This is the container diagram of the [C4 model](https://c4model.com/), a standard way to draw software architecture. It shows the parts that run or store data on their own.

![The analyst uses the command line or the web page. The web page and other programs use the API, which keeps analyses in Azure SQL Database. The sample result files are published with the page.](docs/wiki/images/containers.svg)

The other levels are in the wiki's [System Architecture](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/System-Architecture) guide.

A file becomes figures in two steps. First, each valid record adds to the counts in a Plant Snapshot, and each Invalid Row is listed there with its errors. Then small functions calculate every figure from those counts.

| Part | Where | What it does |
| --- | --- | --- |
| Core | [`core/`](src/manufacturing_data_intelligence/core/) | Reads files, checks records, counts and calculates. It uses only the Python standard library and knows nothing about the API. |
| Command | [`cli.py`](src/manufacturing_data_intelligence/cli.py) | Runs the core on one file, prints the main figures and saves both result files. |
| API | [`api/`](src/manufacturing_data_intelligence/api/) | Analyzes uploaded files and answers requests for their figures, or for those of the built-in sample. It calculates nothing itself; it calls the core. |
| Database | [`infra/sql/`](infra/sql/) | Keeps every uploaded Analysis as one row in Azure SQL Database. |
| Web page | [`web/`](web/) | Shows the sample, which is published with it, or a file uploaded to the API. |
| Pipeline | [`.github/workflows/`](.github/workflows/) | Runs every check on each pull request. From `main`, it updates the API and then publishes the page. |

The main design choices, each with its decision record:

- **Save counts, calculate later.** A figure can't disagree with the counts behind it, and most new metrics don't need the source file again. ([Record 1](docs/adr/0001-counters-first-metrics-on-read.md))
- **Machines are the center of the model.** Every record comes from a Machine, as in the factory, so counts are stored there. They take O(machines × products) space instead of O(rows). Product figures are added up from the Machines, so the two can't disagree. ([Record 2](docs/adr/0002-machine-as-aggregate-root.md))
- **Production Count means Good Parts:** parts from a Completed cycle with no defects. Every other part is a Defective Part, so Total Parts = Production Count + Defective Parts. ([Record 3](docs/adr/0003-production-count-means-good-parts.md))
- **One error excludes the whole row.** Every production figure then covers the same set of records. ([Record 4](docs/adr/0004-exclude-invalid-rows-entirely.md))
- **The API keeps nothing between requests.** Analyses are in the database, so any copy of the API can answer for any of them. ([Record 6](docs/adr/0006-azure-sql-for-analyses.md))
- **One report format.** The results file and the API's summary have the same structure, and the page reads it without calculating metrics. ([Record 7](docs/adr/0007-one-report-format.md))

These are the main architecture practices, and where to see them:

- **Domain-Driven Design.** The classes use the words of the [glossary](GLOSSARY.md), and the production rules live in them. For example, a Machine adds up its own Good Parts.
- **Layers with one-way dependencies.** The API and the command use the core, and the core knows neither. A test fails if the core imports anything outside the standard library.
- **Repository pattern.** The API saves and finds Analyses through one interface, [`SnapshotStore`](src/manufacturing_data_intelligence/api/storage.py). One version uses Azure SQL and another uses memory.
- **Pure functions for the metrics.** They only read a Plant Snapshot, so the same snapshot always gives the same figures.
- **Stateless API.** Copies can be added or removed without losing any uploaded Analysis.
- **Infrastructure as code and automatic delivery.** The API's hosting is described in [`infra/`](infra/), and nothing is published unless every check passes.

The wiki lists [all of them](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/System-Architecture#architecture-practices).

## 3. Technologies used

| Technology | Used for |
| --- | --- |
| [Python](https://www.python.org/) 3.13 | The core, the command and the API |
| [FastAPI](https://fastapi.tiangolo.com/) and [Uvicorn](https://uvicorn.dev/) | The API, and the server that runs it |
| [pydantic-settings](https://github.com/pydantic/pydantic-settings) | Reading the API's settings from the environment |
| [python-multipart](https://github.com/Kludex/python-multipart) | Reading uploaded files in the API |
| [Azure SQL Database](https://learn.microsoft.com/azure/azure-sql/database/) and [mssql-python](https://github.com/microsoft/mssql-python) | Keeping uploaded Analyses, and the driver that connects to it |
| [Azure Container Apps](https://learn.microsoft.com/azure/container-apps/), [Docker](https://www.docker.com/) and [Bicep](https://learn.microsoft.com/azure/azure-resource-manager/bicep/) | Running the API online, packaging it, and describing its infrastructure |
| [Scalar](https://scalar.com/) | The API's interactive documentation |
| HTML, CSS and JavaScript | The web page, with no framework and no build tools |
| [uv](https://docs.astral.sh/uv/) | Installing Python and the packages, at the exact versions in `uv.lock` |
| [pytest](https://docs.pytest.org/), [Ruff](https://docs.astral.sh/ruff/) and [mypy](https://mypy.readthedocs.io/) | Tests, code style and type checks |
| [Node.js](https://nodejs.org/) | Running the page's tests; the page itself doesn't need it |
| [GitHub Actions](https://docs.github.com/en/actions) and [GitHub Pages](https://docs.github.com/en/pages) | Running the checks, updating the API and hosting the page |

## 4. Installation

You need [Git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/getting-started/installation/). If you don't have Python 3.13, uv downloads it for you.

```sh
git clone https://github.com/rodrigofdzr/manufacturing-data-intelligence.git
cd manufacturing-data-intelligence
uv sync
```

To check that it works, run `uv run mdi --help`.

## 5. Run instructions

Run every command from the project folder.

### Analyze a file

```sh
uv run mdi analyze data/sample_data.csv
```

This prints the main figures and writes two files to `output/`:

- `results.json` is the Results Report: figures rounded to two decimals, with breakdowns by Machine and by Product.
- `snapshot.json` is the Plant Snapshot: the exact counts, and every Invalid Row with its errors.

Both files are already in the repository for the sample. Running the command again only changes their `generated_at` time.

For your own file, choose another folder so that the sample results are not replaced:

```sh
uv run mdi analyze path/to/production.csv --output-dir my-results
```

The file must be UTF-8 text and have these columns. Other columns are ignored.

| Column | Accepted values |
| --- | --- |
| `Timestamp` | An ISO 8601 date and time, such as `2026-11-02 06:00:00` |
| `Machine ID`, `Product ID` | Any text that is not empty |
| `Cycle Time` | A number of at least 0 |
| `Production Status` | Exactly `Completed`, `Rejected` or `Downtime` |
| `Defect Count` | A whole number of at least 0 |
| `Temperature` | A number from 0 to 100 |

A JSON file must be an array of objects with the same names. A record with the same timestamp and Machine as an earlier valid one is a Duplicate Record, and only the first is kept.

If the whole file can't be used, for example because a column is missing, the command prints one error, writes nothing and ends with exit code 1.

### Open the web page

The page is at <https://rodrigofdzr.github.io/manufacturing-data-intelligence/>. Choose **Try sample data**, or upload a CSV or JSON file. The first upload can take about a minute, because the API and its database stop when nobody uses them.

To open the page from your own copy, build the site folder and serve it:

```sh
sh scripts/build_site.sh
uv run python -m http.server 8080 --bind 127.0.0.1 --directory _site
```

Go to <http://127.0.0.1:8080> and choose **Try sample data**. After changing the page or the sample results, run the first command again and reload.

To upload files from this copy, also start the API in a second terminal, and let the page call it:

```sh
ALLOWED_ORIGINS=http://127.0.0.1:8080 uv run uvicorn --factory manufacturing_data_intelligence.api.app:create_app
```

### Use the API

The API is online at <https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io/docs>. To start it on your own computer instead:

```sh
uv run uvicorn --factory manufacturing_data_intelligence.api.app:create_app
```

Go to <http://127.0.0.1:8000/docs> for the interactive documentation, which describes every address and can send requests. If port 8000 is taken, add `--port 8001` to the command and use that number in the addresses.

Every figure belongs to an Analysis, which has its own ID. The built-in sample is always there, with the ID `sample`:

```sh
curl http://127.0.0.1:8000/api/v1/analyses/sample/metrics/summary
```

To analyze your own file, upload it in a form field named `file`:

```sh
curl -F "file=@path/to/production.csv" http://127.0.0.1:8000/api/v1/analyses
```

The answer has the new `analysis_id`, the Plant Snapshot and the Results Report. To read the figures again later, use that ID in place of `sample`. Keep it: Analyses can't be listed, and anyone who has the ID can read them.

An upload is refused if it is larger than 10 MB (10,485,760 bytes), is not a CSV or JSON file, is an Unusable File, has more than 20,000 errors, or has more than 10,000 different pairs of Machine and Product. The `MAX_FIELD_ERRORS` and `MAX_PAIRS` settings change the last two limits. The command has no such limits.

These are all the endpoints. Those with `{id}` work with the ID of an upload or with `sample`:

| Method | Endpoint | What it does |
| --- | --- | --- |
| `POST` | `/api/v1/analyses` | Uploads a file and returns its ID, Plant Snapshot and Results Report |
| `GET` | `/api/v1/analyses/{id}/metadata` | The source file's name and when it was analyzed |
| `GET` | `/api/v1/analyses/{id}/metrics/summary` | The whole Results Report |
| `GET` | `/api/v1/analyses/{id}/audit` | Valid and invalid records, and errors by type |
| `GET` | `/api/v1/analyses/{id}/audit/invalid-rows` | The Invalid Rows, with `error_code`, `limit` and `offset` to filter and page |
| `GET` | `/api/v1/analyses/{id}/machines` | Every Machine |
| `GET` | `/api/v1/analyses/{id}/machines/{machine_id}` | One Machine, such as `MC-001` |
| `GET` | `/api/v1/analyses/{id}/products` | Every Product |
| `GET` | `/api/v1/analyses/{id}/products/{product_id}` | One Product, such as `PRD-001` |
| `GET` | `/health` | Whether the API is running |
| `GET` | `/docs` | The interactive documentation |
| `GET` | `/openapi.json` | The OpenAPI 3.1 specification, for tools such as Postman |

Every error has the same format: a `code` for programs and a `message` for people.

On your own computer, Analyses are kept in memory and are gone when the API stops. To keep them in a database, set `DATABASE_CONNECTION_STRING`.

Web pages on other sites can't call the API unless you allow them. List their addresses, separated by commas, in the `ALLOWED_ORIGINS` environment variable or in a `.env` file.

## 6. Sample results

These are the figures for [`data/sample_data.csv`](data/sample_data.csv). They are saved in [`output/results.json`](output/results.json), and the exact counts are in [`output/snapshot.json`](output/snapshot.json).

### Main metrics

| Metric | Result |
| --- | --- |
| Total records | 2,500 |
| Average Cycle Time | 60.67 |
| Total Defects | 382 |
| Production Count by Machine | 2,136 in total, divided as below |
| Error Rate | 0.72% |

Average Cycle Time leaves out Downtime.

| Machine | Production Count |
| --- | --- |
| MC-001 | 259 |
| MC-002 | 271 |
| MC-003 | 262 |
| MC-004 | 265 |
| MC-005 | 266 |
| MC-006 | 257 |
| MC-007 | 279 |
| MC-008 | 277 |

### Other figures

| Figure | Value |
| --- | --- |
| Valid records | 2,482 |
| Invalid Rows | 18 |
| Total Parts | 2,369 |
| Defective Parts | 233 |
| Downtime records | 113 |

Each of the 18 Invalid Rows has one error:

| Error type | Rows | Example from the sample |
| --- | --- | --- |
| `missing_value` | 9 | Row 72 has no cycle time |
| `out_of_range` | 6 | Row 667 has a temperature of 145.0 |
| `invalid_format` | 2 | Row 421 has the timestamp `invalid_timestamp` |
| `duplicate_record` | 1 | Row 2401 repeats an earlier timestamp and Machine |
| `unknown_value` | 0 | None; it would be a status such as `Paused` |

Row numbers count the records, starting at 1 and without the header.

## 7. Tests performed

There are 332 Python tests and 33 page tests, and all of them pass. A test that runs with several inputs counts once for each input.

| Group | Tests | What it proves |
| --- | --- | --- |
| Core | 189 | A source file gives the right counts, figures and errors. This covers every validation rule, CSV and JSON, Unusable Files, saving and loading, and the sample figures. |
| Command | 8 | It writes both files, prints the main figures and explains the files it can't use. |
| API | 121 | Each address gives the right answer, uploads can be looked up by ID, the upload limits work, Analyses are saved in a database and deleted after seven days, errors share one format, and the documented examples are real answers. |
| Independence | 14 | The core imports only the Python standard library. |
| Page | 33 | Figures, breakdowns and Invalid Rows are turned into the right text, every failed upload has a clear message, and no sample name is written into the page's code. |

The expected sample figures were calculated separately from the project's code. Another test checks that the saved files in `output/` are up to date.

Run the Python tests and the code checks:

```sh
uv run pytest
uv run ruff check
uv run ruff format --check
uv run mypy
```

Of the API tests, 27 need a SQL Server and are skipped without one. To run them too, start a temporary server with [Docker](https://www.docker.com/), wait about 30 seconds and run the tests again:

```sh
docker run -d --rm --name mdi-sql --platform linux/amd64 -e ACCEPT_EULA=Y -e MSSQL_SA_PASSWORD='Only-For-Tests-1' -p 127.0.0.1:14333:1433 mcr.microsoft.com/mssql/server:2025-latest
export TEST_SQL_SERVER='Server=127.0.0.1,14333;UID=sa;PWD=Only-For-Tests-1;Encrypt=yes;TrustServerCertificate=yes'
uv run pytest
```

Run the page's tests, which need [Node.js](https://nodejs.org/) 22 or later:

```sh
node --test tests/web/*.test.js
```

GitHub Actions runs all of these on every pull request and on every change to `main`, and checks that the API's container image starts and answers. The page and the API are only updated if everything passes.

**Not tested:**

- The page in Safari or Firefox, on a real phone, or with a real screen reader. It was only opened in Chrome on a Mac, and no automatic test uses a browser.

## 8. Known limitations

- **No user accounts.** An ID that can't be guessed is all that protects an uploaded Analysis, and the number of uploads is not limited.
- **No trends over time and no temperature figures.** Both values are checked and then dropped, which keeps the snapshot small. ([Record 5](docs/adr/0005-no-time-dimension.md))
- **Some good values are lost.** A row with only a wrong temperature is left out completely. ([Record 4](docs/adr/0004-exclude-invalid-rows-entirely.md))
- **Values are never corrected.** Spaces around a value are removed, but `completed` is an unknown status, not a guess at `Completed`.
- **One file at a time.** Snapshots can't be added together, because a duplicate that spans two files would be counted twice. ([Record 1](docs/adr/0001-counters-first-metrics-on-read.md))
- **Memory grows with the file.** The text of a JSON file is loaded whole, while a CSV file is read row by row. For both, one small key per valid row is kept to find duplicates.
- **Limits can only be changed in code.** They are in `ValidationRules`; neither the command nor the API has an option for them.
- **Average Cycle Time has no unit**, because the source file doesn't give one.
- **The first upload after a quiet period is slow.** The API and its free database stop when nobody uses them, and need about a minute to start again.
- **The free database has a monthly limit.** If it is used up, uploads stop working until the next month. The sample still works.
- **Uploads are deleted after seven days**, the next time somebody uploads a file.
- **Files are analyzed during the upload.** Files much larger than 10 MB would need a queue and background workers.

## 9. AI tools used and what each was for

I used **Claude Code (Anthropic)** as a coding agent. I made most of the architecture decisions, and I reviewed and approved the output.

The work was driven by a written specification:

1. **Design.** Claude Code questioned my design to find gaps before any code was written.
2. **Specification.** The full spec is published as [issue #1](https://github.com/rodrigofdzr/manufacturing-data-intelligence/issues/1).
3. **Tickets.** The spec was divided into [tickets](https://github.com/rodrigofdzr/manufacturing-data-intelligence/issues?q=is%3Aissue), each with its own acceptance criteria.
4. **Build.** Coding agents worked on one ticket each. They wrote the tests, the code and the documentation.
5. **Automatic review.** Claude Code checked each ticket against its criteria before merging it.
6. **My review.** I read and debugged the code myself, questioned what looked repeated or unclear, and approved each change.
