![Deployment: GitHub Actions publishes the page to GitHub Pages, stores the API image in the Container Registry and updates the app on Azure Container Apps, which uses Azure SQL Database.](images/deployment.svg)

## What runs where

| Part | Where | Details |
| --- | --- | --- |
| Web page | GitHub Pages | Static files, with the sample results |
| API | Azure Container Apps | 0 to 3 copies, each with 0.25 CPU and 0.5 GB of memory |
| Database | Azure SQL Database, free tier | One table, `analysis_snapshots` |
| API image | GitHub Container Registry | Runs as a user without administrator rights |

## What happens after a change

```mermaid
flowchart LR
    subgraph CI["CI: ci.yml"]
        check["check<br/>style, types, Python tests"] --> image
        sql["sql-tests<br/>real SQL Server"] --> image
        page["page-tests<br/>Node.js"] --> image
        image["api-image<br/>build and try the image"]
    end
    subgraph CD["CD: cd.yml, only on main"]
        push["push-image<br/>Container Registry"] --> deploy["deploy-api<br/>update Azure"]
        deploy --> publish["publish-page<br/>GitHub Pages"]
    end
    image --> push
```

Two workflows share the work. [`ci.yml`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/.github/workflows/ci.yml) checks a change, and [`cd.yml`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/.github/workflows/cd.yml) releases it. The names are their jobs.

1. A pull request runs only `ci.yml`. It builds the API image and checks that it answers, but publishes nothing.
2. A merge into `main` runs `cd.yml`, which starts with all the jobs of `ci.yml`. Then `push-image` stores the image that was just tried in the Container Registry.
3. `deploy-api` updates the app on Azure. It then waits up to three minutes until `/health` reports the new `commit`, because the old version can still answer while the new one starts.
4. `publish-page` runs last, because a new page may need something that only the new API answers.

If a check fails, nothing is published. If a new version of the API doesn't start, the old one keeps running and the page isn't published.

## No stored passwords

- **The pipeline signs in to Azure with OpenID Connect.** GitHub proves which repository is asking, and Azure only trusts this one. The pipeline's identity can only change this app.
- **The API signs in to the database with a managed identity.** It may read, add and delete rows in its own table, and nothing else.

## Set it up

These steps are done once, by hand.

1. Create the table with [`create_analysis_snapshots.sql`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/infra/sql/create_analysis_snapshots.sql). It is safe to run twice and changes no other table. A new database doesn't need the migration script below.
2. Give the API access with [`grant_api_access.sql`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/infra/sql/grant_api_access.sql), after writing the name of its identity in the file.
3. Let the pipeline's identity trust this repository's `production` environment, and save its IDs there as the secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` and `AZURE_SUBSCRIPTION_ID`. Only `main` may use that environment.
4. After the first image is pushed, make its package public, so that Azure can download it.
5. Look at what [`main.bicep`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/infra/main.bicep) would change with `az deployment group what-if`, and then apply it. The command is at the top of the file.

## Update an older database

The IDs of Analyses were once text of 32 digits, and are now of the type `uniqueidentifier`. A table made before that change needs [`change_analysis_ids_to_uuid.sql`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/infra/sql/change_analysis_ids_to_uuid.sql), once. The pipeline doesn't run it, because neither the pipeline nor the API may change tables.

1. Have the script ready, and be signed in to the database as an administrator.
2. Merge the new version into `main`, and wait until `deploy-api` succeeds.
3. Run the script straight away.

Between the release and the end of the script, uploads and lookups return a 503, because the new API can't use the old column. The sample keeps working, so `deploy-api` succeeds before the script has run.

Every Analysis keeps its ID, and the API keeps its permissions. An error undoes everything, and running the script again does nothing. A version of the API from before the change can't use the new column.

## Settings of the API

| Setting | Meaning | Default |
| --- | --- | --- |
| `DATABASE_CONNECTION_STRING` | The database for Analyses | Empty: they are kept in memory, up to 100 MB, and the oldest are removed first |
| `ALLOWED_ORIGINS` | Web addresses that may call the API, separated by commas | None |
| `MAX_FIELD_ERRORS` | The most errors in an upload | 20,000 |
| `MAX_PAIRS` | The most pairs of Machine and Product in an upload | 10,000 |
| `COMMIT` | The version that `/health` reports; the container image sets it | `unknown` |

They are read from the environment or from a `.env` file.

## Waking up

The API and the database both stop when nobody uses them, which saves money. The API starts with the next request. The database can take about a minute more, and the API waits for it. If it still doesn't answer, the API returns a 503, and the page asks the visitor to try again.

The sample on the page needs neither of them, so it is always available.

## Growing further

- **More visitors:** Azure adds copies of the API, up to three. They share the database, so any copy can answer for any Analysis.
- **Much larger files:** they would need a queue and background workers, because a file is analyzed during its request.
- **A busier database:** the free tier has one core and a monthly limit. When the limit is used up, uploads stop working until the next month. A paid tier needs no change in the code.

## Update this wiki

These pages are edited in the repository, in [`docs/wiki/`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/tree/main/docs/wiki), and then copied here. Run this from the project folder:

```sh
git clone https://github.com/rodrigofdzr/manufacturing-data-intelligence.wiki.git ../mdi-wiki
cp -R docs/wiki/. ../mdi-wiki/
cd ../mdi-wiki
git add -A
git commit -m "Update the wiki from docs/wiki"
git push
```

Links between pages use full addresses, so that they work both here and in the repository.
