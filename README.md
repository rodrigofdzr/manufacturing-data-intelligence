# Manufacturing Data Intelligence

Reads a CSV or JSON file of production records, checks every record, and reports production figures from the valid ones only. Each record it leaves out is listed with all the reasons.

You can use it as a command, an API or a web page. The command and the API analyze your own files; the page only shows the sample file for now. To see the sample results without installing anything, open the [web page](https://rodrigofdzr.github.io/manufacturing-data-intelligence/).

Words with capitals, such as Good Part, are defined in the [glossary](GLOSSARY.md).

## 1. Problem description

Production lines record what every machine does, but the raw files can't be trusted as they are. Some records have missing values, impossible numbers, unreadable dates or duplicates.

Someone who needs production figures then has to clean the file by hand. They can't easily show which records were left out or why, and they have to start again for the next file.

This project does that work the same way every time. It answers two questions:

- **What was produced?** Parts made, defects and Average Cycle Time, by Machine and by Product.
- **How far can the file be trusted?** The Error Rate, and every Invalid Row with its row number, its original values and its errors.

## 2. Solution architecture

```mermaid
flowchart TB
    source["Source file<br/>CSV or JSON"] -->|"mdi command"| check

    subgraph core["Core"]
        check["Check every record"]
        snapshot["Plant Snapshot<br/>exact counts and Invalid Rows"]
        metrics["Metrics<br/>one small function per figure"]
        report["Results Report<br/>rounded figures"]
        check -->|"valid records are counted,<br/>Invalid Rows are listed"| snapshot
        snapshot --> metrics --> report
    end

    snapshot --> snapshotFile[("snapshot.json")]
    report --> resultsFile[("results.json")]

    resultsFile --> analyst(["Analyst<br/>reads the files"])
    resultsFile -->|"sample"| page["Web page"]
    snapshotFile -->|"sample"| page
    snapshotFile -->|"sample"| api["API, running the<br/>same core on uploads"]

    page --> visitor(["Visitor"])
    api <-->|"upload a file,<br/>read its figures"| integrator(["Other programs"])
```

A file becomes figures in two steps. First, each valid record adds to the counts in a Plant Snapshot, and each Invalid Row is listed there with its errors. Then small functions calculate every figure from those counts.

| Part | Where | What it does |
| --- | --- | --- |
| Core | [`core/`](src/manufacturing_data_intelligence/core/) | Reads files, checks records, counts and calculates. It uses only the Python standard library and knows nothing about the API. |
| Command | [`cli.py`](src/manufacturing_data_intelligence/cli.py) | Runs the core on one file, prints the main figures and saves both result files. |
| API | [`api/`](src/manufacturing_data_intelligence/api/) | Analyzes uploaded files and answers requests for their figures, or for those of the built-in sample. It calculates nothing itself; it calls the core. |
| Web page | [`web/`](web/) | Shows the saved sample results. It is a static page and doesn't need the API. |
| Pipeline | [`ci.yml`](.github/workflows/ci.yml) | Runs every check on each pull request, and publishes the page from `main`. |

The main design choices, each with its decision record:

- **Save counts, calculate later.** A figure can't disagree with the counts behind it, and most new metrics don't need the source file again. ([Record 1](docs/adr/0001-counters-first-metrics-on-read.md))
- **Machines are the center of the model.** Every record comes from a Machine, so counts are stored there. Product figures are added up from the Machines, so the two can't drift apart. ([Record 2](docs/adr/0002-machine-as-aggregate-root.md))
- **Production Count means Good Parts.** Total Parts and Defective Parts are always reported next to it. ([Record 3](docs/adr/0003-production-count-means-good-parts.md))
- **One error excludes the whole row.** Every production figure then covers the same set of records. ([Record 4](docs/adr/0004-exclude-invalid-rows-entirely.md))
- **One report format.** The results file and the API's summary have the same structure, and the page reads it without calculating metrics. ([Record 7](docs/adr/0007-one-report-format.md))

## 3. Technologies used

| Technology | Used for |
| --- | --- |
| [Python](https://www.python.org/) 3.13 | The core, the command and the API |
| [FastAPI](https://fastapi.tiangolo.com/) and [Uvicorn](https://uvicorn.dev/) | The API, and the server that runs it |
| [pydantic-settings](https://github.com/pydantic/pydantic-settings) | Reading the API's settings from the environment |
| [python-multipart](https://github.com/Kludex/python-multipart) | Reading uploaded files in the API |
| [Scalar](https://scalar.com/) | The API's interactive documentation |
| HTML, CSS and JavaScript | The web page, with no framework and no build tools |
| [uv](https://docs.astral.sh/uv/) | Installing Python and the packages, at the exact versions in `uv.lock` |
| [pytest](https://docs.pytest.org/), [Ruff](https://docs.astral.sh/ruff/) and [mypy](https://mypy.readthedocs.io/) | Tests, code style and type checks |
| [Node.js](https://nodejs.org/) | Running the page's tests; the page itself doesn't need it |
| [GitHub Actions](https://docs.github.com/en/actions) and [GitHub Pages](https://docs.github.com/en/pages) | Running the checks and hosting the page |

## 4. Installation

You need [Git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/getting-started/installation/). If you don't have Python 3.13, uv downloads it for you.

```sh
git clone https://github.com/rodrigofdzr/manufacturing-data-intelligence.git
cd manufacturing-data-intelligence
uv sync
```

To check that it works, run `uv run mdi --help`.

### On Windows

The API's sample file is a symbolic link to `output/snapshot.json`, and Git on Windows may write a small text file in its place. The command still works, but the API doesn't start and its tests fail with a `JSONDecodeError`.

To solve it, turn on Developer Mode in the Windows settings, so that Git is allowed to create links. Then run these commands in Git Bash, in the project folder:

```sh
git config core.symlinks true
rm src/manufacturing_data_intelligence/api/sample_snapshot.json
git checkout -- src/manufacturing_data_intelligence/api/sample_snapshot.json
```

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

The page is published at <https://rodrigofdzr.github.io/manufacturing-data-intelligence/>. To open it from your own copy, build the site folder and serve it:

```sh
sh scripts/build_site.sh
uv run python -m http.server 8080 --bind 127.0.0.1 --directory _site
```

Go to <http://127.0.0.1:8080> and choose **Try sample data**. After changing the page or the sample results, run the first command again and reload.

### Start the API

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

The answer has the new `analysis_id` and the Plant Snapshot. Use that ID in place of `sample` to read the figures. Keep it: Analyses can't be listed, and anyone who has the ID can read them.

An upload is refused if it is larger than 10 MB (10,485,760 bytes), is not a CSV or JSON file, is an Unusable File, has more than 20,000 errors, or has more than 10,000 different pairs of Machine and Product. The `MAX_FIELD_ERRORS` and `MAX_PAIRS` settings change the last two limits. The command has no such limits.

These addresses come after `/api/v1/analyses/` and the ID:

| Address | Answer |
| --- | --- |
| `/metadata` | The source file's name and when it was analyzed |
| `/metrics/summary` | The whole Results Report |
| `/audit` | Valid and invalid records, and errors by type |
| `/audit/invalid-rows` | The Invalid Rows, with `error_code`, `limit` and `offset` to filter and page |
| `/machines`, `/machines/MC-001` | Every Machine, or one |
| `/products`, `/products/PRD-001` | Every Product, or one |

`/health` says whether the API is running. Every error has the same format: a `code` for programs and a `message` for people.

Web pages on other sites can't call the API unless you allow them. List their addresses, separated by commas, in the `ALLOWED_ORIGINS` environment variable or in a `.env` file.

## 6. Sample results

These are the figures for [`data/sample_data.csv`](data/sample_data.csv). They are saved in [`output/results.json`](output/results.json), and the exact counts are in [`output/snapshot.json`](output/snapshot.json).

| Figure | Value |
| --- | --- |
| Total records | 2,500 |
| Valid records | 2,482 |
| Invalid Rows | 18 |
| Error Rate | 0.72% |
| Average Cycle Time, without Downtime | 60.67 |
| Total Defects | 382 |
| Total Parts | 2,369 |
| Good Parts (Production Count) | 2,136 |
| Defective Parts | 233 |

**Production Count means Good Parts:** parts from a Completed cycle with no defects. If you expected every part made, use Total Parts.

- Total Parts = Good Parts + Defective Parts: 2,369 = 2,136 + 233.
- The other 113 valid records are Downtime, which makes no part.
- A Defective Part counts once, however many defects it has. That is why 233 parts can have 382 defects.

| Machine | Total Parts | Good Parts (Production Count) | Defective Parts |
| --- | --- | --- | --- |
| MC-001 | 288 | 259 | 29 |
| MC-002 | 300 | 271 | 29 |
| MC-003 | 291 | 262 | 29 |
| MC-004 | 292 | 265 | 27 |
| MC-005 | 297 | 266 | 31 |
| MC-006 | 297 | 257 | 40 |
| MC-007 | 304 | 279 | 25 |
| MC-008 | 300 | 277 | 23 |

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

There are 290 Python tests and 24 page tests, and all of them pass. A test that runs with several inputs counts once for each input.

| Group | Tests | What it proves |
| --- | --- | --- |
| Core | 189 | A source file gives the right counts, figures and errors. This covers every validation rule, CSV and JSON, Unusable Files, saving and loading, and the sample figures. |
| Command | 8 | It writes both files, prints the main figures and explains the files it can't use. |
| API | 79 | Each address gives the right answer, uploads can be looked up by ID, the upload limits work, errors share one format, and the documented examples are real answers. |
| Independence | 14 | The core imports only the Python standard library. |
| Page | 24 | Figures, breakdowns and Invalid Rows are turned into the right text, and no sample name is written into the page's code. |

The expected sample figures were calculated separately from the project's code. Another test checks that the saved files in `output/` are up to date.

Run the Python tests and the code checks:

```sh
uv run pytest
uv run ruff check
uv run ruff format --check
uv run mypy
```

Run the page's tests, which need [Node.js](https://nodejs.org/) 22 or later:

```sh
node --test tests/web/*.test.js
```

GitHub Actions runs all of these on every pull request and on every change to `main`. The page is only published if they pass.

**Not tested:**

- The page in Safari or Firefox, on a real phone, or with a real screen reader. It was only opened in Chrome on a Mac, and no automatic test uses a browser.
- Anything on Windows. The automatic checks run on Linux.

## 8. Known limitations

**Not available yet**

- **Uploads on the page.** Its upload button is turned off. Use the command or the API for your own file.
- **Lasting storage for uploads.** The API keeps Analyses in memory, so they are gone when it stops. It keeps at most 100 MB and removes the oldest first. Analyses older than seven days are removed when a new one is created. [Record 6](docs/adr/0006-azure-sql-for-analyses.md) describes a database for them, with its costs, but it has not been built.
- **A hosted API.** It only runs on your own computer.

**Results of the design**

- **No user accounts.** An ID that can't be guessed is all that protects an uploaded Analysis, and the number of uploads is not limited.
- **No trends over time and no temperature figures.** Both values are checked and then dropped, which keeps the snapshot small. ([Record 5](docs/adr/0005-no-time-dimension.md))
- **Some good values are lost.** A row with only a wrong temperature is left out completely. ([Record 4](docs/adr/0004-exclude-invalid-rows-entirely.md))
- **Values are never corrected.** Spaces around a value are removed, but `completed` is an unknown status, not a guess at `Completed`.
- **One file at a time.** Snapshots can't be added together, because a duplicate that spans two files would be counted twice. ([Record 1](docs/adr/0001-counters-first-metrics-on-read.md))
- **Memory grows with the file.** The text of a JSON file is loaded whole, while a CSV file is read row by row. For both, one small key per valid row is kept to find duplicates.
- **Limits can only be changed in code.** They are in `ValidationRules`; neither the command nor the API has an option for them.
- **Average Cycle Time has no unit**, because the source file doesn't give one.

**Setup**

- **Windows may need one extra step.** The API's sample file is a symbolic link, which Git on Windows may not create. [Installation](#on-windows) says how to solve it.
- **The API's documentation page needs an internet connection**, because it loads Scalar from a public server. The API itself doesn't.

## 9. AI tools used and what each was for

**Claude Code (Anthropic)** was used to:

- question and refine the design before any code was written
- write the specification and divide it into tickets
- write the code, the tests, the page and the documentation, in separate steps
- calculate the expected sample figures with separate scripts, and compare them with the project's results
- review each step

The project's author made the final design decisions, often by choosing between options that Claude Code suggested. Decisions that came from the author include the meaning of Production Count, Machines as the center of the model, looking up uploads by ID, and Azure SQL as the storage. The last one is only a decision; it is not built yet.

[AUTHOR TO CONFIRM: any other AI tools used and what each was for, or that there were none.]

[AUTHOR TO CONFIRM: what you reviewed, tested or wrote yourself.]
