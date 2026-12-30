# Manufacturing Data Intelligence

[![CD](https://github.com/rodrigofdzr/manufacturing-data-intelligence/actions/workflows/cd.yml/badge.svg?branch=main)](https://github.com/rodrigofdzr/manufacturing-data-intelligence/actions/workflows/cd.yml)
[![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://docs.astral.sh/uv/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://docs.astral.sh/ruff/)
[![mypy: strict](https://img.shields.io/badge/mypy-strict-2A6DB2)](https://mypy.readthedocs.io/)

Reads a CSV or JSON file of production records, checks every record, and reports production figures from the valid ones only. Each record it leaves out is listed with all the reasons.

**[See how it works](https://rodrigofdzr.github.io/manufacturing-data-intelligence/)**: a page that follows rows of the sample through the code, step by step. On its last step you can try the sample or a file of your own, without installing anything.

You can use it in two ways:

- **[API](https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io/docs):** upload files and read their figures, from the interactive documentation or from other programs.
- **Command:** analyze files on your own computer.

The [wiki](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki) explains the architecture, the domain model and the API in more detail.

Words with capitals, such as Good Part, are defined in the [glossary](GLOSSARY.md).

## 1. Problem description

Production lines record what every machine does, but the raw files can't be trusted as they are. Some records have missing values, impossible numbers, unreadable dates or duplicates.

Someone who needs production figures then has to clean the file by hand. They can't easily show which records were left out or why, and they have to start again for the next file.

This project does that work the same way every time. It answers two questions:

- **What was produced?** Parts made and defects by Machine and by Product, and Average Cycle Time by Machine.
- **How far can the file be trusted?** The Error Rate, and every Invalid Row with its row number, its original values and its errors.

## 2. Solution architecture

This is the container diagram of the [C4 model](https://c4model.com/), a standard way to draw software architecture. It shows the parts that run or store data on their own.

![The analyst uses the command line or the web page. The web page and other programs use the API, which keeps analyses in Azure SQL Database.](docs/wiki/images/containers.svg)

The other levels are in the wiki's [System Architecture](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/System-Architecture) guide.

A file becomes figures in two steps. First, each valid record adds to the counts in a Plant Snapshot, and each Invalid Row is listed there with its errors. Then small functions calculate every figure from those counts.

| Part | Where | What it does |
| --- | --- | --- |
| Core | [`core/`](src/manufacturing_data_intelligence/core/) | Reads files, checks records, counts and calculates. It uses only the Python standard library. |
| Command | [`cli.py`](src/manufacturing_data_intelligence/cli.py) | Runs the core on one file, prints the main figures and saves both result files. |
| API | [`api/`](src/manufacturing_data_intelligence/api/) | Analyzes uploaded files and answers requests for their figures, or for those of the built-in sample. It calculates nothing itself; it calls the core. |
| Database | [`infra/sql/`](infra/sql/) | Keeps every uploaded Analysis as one row in Azure SQL Database. |
| Web page | [`web/`](web/) | Explains how the project works, and shows the figures of the sample or of an uploaded file. It is built from the code, the sample and the diagrams. |
| Pipeline | [`.github/workflows/`](.github/workflows/) | `ci.yml` runs every check on each pull request. `cd.yml` runs them again on `main`, then updates the API and publishes the page and the wiki. |

Three choices shape the figures:

- **Only counts are saved.** Figures are calculated from them, so a figure can't disagree with the counts behind it.
- **Production Count means Good Parts:** parts from a Completed cycle with no defects. Every other part is a Defective Part, so Total Parts = Production Count + Defective Parts.
- **One error excludes the whole row.** Every production figure then covers the same set of records.

The wiki has all the [design decisions](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/Design-Decisions), with their alternatives and costs, and the [architecture practices](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/System-Architecture#architecture-practices), such as Domain-Driven Design and the Repository pattern.

### Repository structure

The project is an installable Python package, so some files of the assessment's reference layout have an equivalent here:

| Reference file | In this repository |
| --- | --- |
| `requirements.txt` | [`pyproject.toml`](pyproject.toml), with exact versions in [`uv.lock`](uv.lock) |
| `data/sample_data.csv` | [`data/sample_data.csv`](data/sample_data.csv) |
| `src/main.py` | [`cli.py`](src/manufacturing_data_intelligence/cli.py), run as `mdi` |
| `src/processing.py` | [`readers.py`](src/manufacturing_data_intelligence/core/readers.py), [`validation.py`](src/manufacturing_data_intelligence/core/validation.py) and [`ingestion.py`](src/manufacturing_data_intelligence/core/ingestion.py) |
| `src/analytics.py` | [`metrics.py`](src/manufacturing_data_intelligence/core/metrics.py) and [`report.py`](src/manufacturing_data_intelligence/core/report.py) |
| `tests/test_processing.py` | [`tests/`](tests/) |
| `output/results.json` | [`output/results.json`](output/results.json) |
| `docs/architecture.md` | [`docs/wiki/System-Architecture.md`](docs/wiki/System-Architecture.md) |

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
| [Astro](https://astro.build/) and [TypeScript](https://www.typescriptlang.org/) | The web page, which is built into static files |
| [uv](https://docs.astral.sh/uv/) | Installing Python and the packages, at the exact versions in `uv.lock` |
| [pytest](https://docs.pytest.org/), [Ruff](https://docs.astral.sh/ruff/) and [mypy](https://mypy.readthedocs.io/) | Tests, code style and type checks |
| [Node.js](https://nodejs.org/) | Building the web page and running its tests |
| [GitHub Actions](https://docs.github.com/en/actions) and [GitHub Pages](https://docs.github.com/en/pages) | Running the checks, updating the API and the wiki, and hosting the page |

## 4. Installation instructions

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

### Build the web page

The page is at <https://rodrigofdzr.github.io/manufacturing-data-intelligence/>. To build it from your own copy, which needs [Node.js](https://nodejs.org/) too, and open it:

```sh
cd web
npm install
npm run preview
```

Go to <http://localhost:4321/manufacturing-data-intelligence>. The build runs the core on the sample, copies the code it shows from `src/` and takes the deployment diagram from the wiki. After a change to any of them, run the last command again and reload. The [page's own README](web/README.md) explains how to work on it and how to upload files from it. If the page shows code that no longer exists, the build stops with an error.

The memory figures on the page were measured with one million made-up records. To measure them on your computer, which takes about 15 seconds:

```sh
uv run python scripts/measure_memory.py
```

### Use the API

The API is online at <https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io/docs>. To start it on your own computer instead:

```sh
uv run uvicorn --factory manufacturing_data_intelligence.api.app:create_app
```

Go to <http://127.0.0.1:8000/docs> for the interactive documentation, which describes every address in four sections (Summary, Data quality, Machines and Products) and can send requests. If port 8000 is taken, add `--port 8001` to the command and use that number in the addresses.

Every figure belongs to an Analysis, which has its own ID. The built-in sample is always there, with the ID `sample`:

```sh
curl http://127.0.0.1:8000/api/v1/summary/sample
```

To analyze your own file, upload it in a form field named `file`:

```sh
curl -F "file=@path/to/production.csv" http://127.0.0.1:8000/api/v1/analyses
```

The answer has the new `analysis_id`, the Plant Snapshot and the Results Report. To read the figures again later, use that ID in place of `sample`. If you lose it, `GET /api/v1/analyses` lists every Analysis. Anyone can use that list and read the results.

Uploads can have at most 10 MB. The [API Reference](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/API-Reference) lists every endpoint, limit and error code.

On your own computer, Analyses are kept in memory and are gone when the API stops. To keep them in a database, set `DATABASE_CONNECTION_STRING`.

Web pages on other sites can't call the API unless you allow them. List their addresses, separated by commas, in the `ALLOWED_ORIGINS` environment variable or in a `.env` file.

## 6. Sample results

These are the figures for [`data/sample_data.csv`](data/sample_data.csv). They are saved in [`output/results.json`](output/results.json), and the exact counts are in [`output/snapshot.json`](output/snapshot.json).

### Main metrics

| Required metric | Result | How it is calculated |
| --- | --- | --- |
| Total number of input records | 2,500 | Valid records + Invalid Rows |
| Average cycle time | 60.67 | Mean of the valid cycles that are not Downtime |
| Total defects | 382 | Sum of `Defect Count` over the valid records |
| Production count by machine | 2,136 in total, divided as below | Good Parts of each Machine |
| Percentage of records with errors (Error Rate) | 0.72% | 18 ÷ 2,500 × 100 |

Downtime records have a cycle time of 0.0 in the sample, so counting them would lower the average to 57.90. The wiki explains [each choice that changes a metric](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/Domain-Model#choices-that-change-a-metric).

| Machine | Production Count | Average Cycle Time |
| --- | --- | --- |
| MC-001 | 259 | 51.87 |
| MC-002 | 271 | 54.28 |
| MC-003 | 262 | 57.09 |
| MC-004 | 265 | 58.89 |
| MC-005 | 266 | 61.58 |
| MC-006 | 257 | 64.63 |
| MC-007 | 279 | 67.12 |
| MC-008 | 277 | 69.32 |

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

There are 376 Python tests and 4 JavaScript tests, and all of them pass. A test that runs with several inputs counts once for each input.

| Group | Tests | What it proves |
| --- | --- | --- |
| Core | 189 | A source file gives the right counts, figures and errors. This covers every validation rule, CSV and JSON, Unusable Files, saving and loading, and the sample figures. |
| Command | 8 | It writes both files, prints the main figures and explains the files it can't use. |
| API | 152 | Each address gives the right answer, uploads can be listed and looked up by ID, the upload limits work, Analyses are saved in a database and deleted after seven days, an older database can be updated without losing any, errors share one format, and the documented examples are real answers. |
| Independence | 14 | The core imports only the Python standard library. |
| Page | 17 | Its figures are the published ones, every record is drawn once, the rows it follows change the right counts, its diagram uses only colors that the page has, code that no longer exists stops the build, and the step buttons go to the right place. |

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

Run the page's JavaScript tests, which need [Node.js](https://nodejs.org/) 22 or later:

```sh
node --test tests/web/*.test.js
```

GitHub Actions runs all of these on every pull request and on every change to `main`. It also builds the page, and checks that the API's container image starts and answers. The API, the page and the wiki are only updated if everything passes.

**Not tested:**

- The page in Safari or Firefox, on a real phone, or with a real screen reader. It was only opened in Chrome on a Mac, at computer and phone sizes, and no automatic test uses a browser.

## 8. Known limitations

- **No user accounts.** Anyone can list all Analyses and read their results, and the number of uploads is not limited. Don't upload confidential files.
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

## 9. AI tools used and what I used each one for

I used **Claude Code (Anthropic)** as a coding agent. I made most of the architecture decisions, and I reviewed and approved the output.

The work was driven by a written specification:

1. **Design.** Claude Code questioned my design to find gaps before any code was written.
2. **Specification.** The full spec is published as [issue #1](https://github.com/rodrigofdzr/manufacturing-data-intelligence/issues/1).
3. **Tickets.** The spec was divided into [tickets](https://github.com/rodrigofdzr/manufacturing-data-intelligence/issues?q=is%3Aissue), each with its own acceptance criteria.
4. **Build.** Coding agents worked on one ticket each. They wrote the tests, the code and the documentation.
5. **Automatic review.** Claude Code checked each ticket against its criteria before merging it.
6. **My review.** I read and debugged the code myself, questioned what looked repeated or unclear, and approved each change.
