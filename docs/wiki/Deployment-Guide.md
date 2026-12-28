# Deployment Guide

![Deployment: GitHub Actions publishes the page to GitHub Pages, stores the API image in the Container Registry and updates the app on Azure Container Apps, which uses Azure SQL Database.](images/deployment.svg)

## What runs where

| Part | Where | Details |
| --- | --- | --- |
| Web page | GitHub Pages | Static files, with the sample results |
| API | Azure Container Apps | 0 to 3 copies, each with 0.25 CPU and 0.5 GB of memory |
| Database | Azure SQL Database, free tier | One table, `analysis_snapshots` |
| API image | GitHub Container Registry | Runs as a user without administrator rights |

## What happens after a change

1. A pull request runs every check: code style, types, Python tests, page tests and the database tests against a real SQL Server.
2. After a merge into `main`, the same checks run again.
3. If they pass, the pipeline publishes the page, builds the API image and updates the app on Azure.
4. The pipeline then calls `/health` to check that the API answers.

If a check fails, nothing is published. If a new version of the API doesn't start, the old one keeps running.

## No stored passwords

- **The pipeline signs in to Azure with OpenID Connect.** GitHub proves which repository is asking, and Azure only trusts this one. The pipeline's identity can only change this app.
- **The API signs in to the database with a managed identity.** It may read, add and delete rows in its own table, and nothing else.

## Set it up

These steps are done once, by hand.

1. Create the table with [`create_analysis_snapshots.sql`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/infra/sql/create_analysis_snapshots.sql). It is safe to run twice and changes no other table.
2. Give the API access with [`grant_api_access.sql`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/infra/sql/grant_api_access.sql), after writing the name of its identity in the file.
3. Let the pipeline's identity trust this repository's `production` environment.
4. Look at what the Bicep files in [`infra/`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/tree/main/infra) would change with `az deployment group what-if`, and then apply them.

## Settings of the API

| Setting | Meaning | Default |
| --- | --- | --- |
| `DATABASE_CONNECTION_STRING` | The database for Analyses | Empty: they are kept in memory |
| `ALLOWED_ORIGINS` | Web addresses that may call the API, separated by commas | None |
| `MAX_FIELD_ERRORS` | The most errors in an upload | 20,000 |
| `MAX_PAIRS` | The most pairs of Machine and Product in an upload | 10,000 |

## Waking up

The API and the database both stop when nobody uses them, which saves money. The API starts with the next request. The database can take about a minute more, and the API waits for it. If it still doesn't answer, the API returns a 503, and the page asks the visitor to try again.

The sample on the page needs neither of them, so it is always available.

## Growing further

- **More visitors:** Azure adds copies of the API, up to three. They share the database, so any copy can answer for any Analysis.
- **Much larger files:** they would need a queue and background workers, because a file is analyzed during its request.
- **A busier database:** the free tier has one core and a monthly limit. A paid tier needs no change in the code.
