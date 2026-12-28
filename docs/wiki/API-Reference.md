- **Online:** `https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io`
- **On your own computer:** `http://127.0.0.1:8000`, after starting it as the [README](https://github.com/rodrigofdzr/manufacturing-data-intelligence#use-the-api) explains
- **Interactive documentation:** `/docs`, where you can send requests

The online API stops when nobody uses it, so the first request can take longer.

## Endpoints

`{id}` is the ID of an uploaded Analysis, or `sample` for the built-in one.

| Method | Endpoint | What it does |
| --- | --- | --- |
| `POST` | `/api/v1/analyses` | Uploads a file and returns its ID, Plant Snapshot and Results Report |
| `GET` | `/api/v1/analyses/{id}/metadata` | The source file's name and when it was analyzed |
| `GET` | `/api/v1/analyses/{id}/metrics/summary` | The whole Results Report |
| `GET` | `/api/v1/analyses/{id}/audit` | Valid and invalid records, and errors by type |
| `GET` | `/api/v1/analyses/{id}/audit/invalid-rows` | The Invalid Rows, in pages |
| `GET` | `/api/v1/analyses/{id}/machines` | Every Machine |
| `GET` | `/api/v1/analyses/{id}/machines/{machine_id}` | One Machine |
| `GET` | `/api/v1/analyses/{id}/products` | Every Product |
| `GET` | `/api/v1/analyses/{id}/products/{product_id}` | One Product |
| `GET` | `/health` | Whether the API is running |
| `GET` | `/docs` | The interactive documentation |
| `GET` | `/openapi.json` | The OpenAPI 3.1 specification, for tools such as Postman |

`audit/invalid-rows` accepts these parameters:

| Parameter | Meaning | Default |
| --- | --- | --- |
| `error_code` | Only rows with this type of error | All types |
| `limit` | The most rows to return, from 1 to 500 | 50 |
| `offset` | How many rows to skip | 0 |

```sh
curl "http://127.0.0.1:8000/api/v1/analyses/sample/audit/invalid-rows?error_code=duplicate_record"
```

```json
{
  "total_rows": 1,
  "limit": 50,
  "offset": 0,
  "rows": [
    {
      "row_number": 2401,
      "errors": [
        {
          "field": null,
          "code": "duplicate_record",
          "raw_value": {"Timestamp": "2026-11-07 05:57:00", "Machine ID": "MC-008"},
          "message": "Duplicate of an earlier valid record"
        }
      ]
    }
  ]
}
```

`total_rows` counts every row that matches the filter, not only the ones on this page.

## Upload a file

Send the file in a form field named `file`:

```sh
curl -F "file=@production.csv" https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io/api/v1/analyses
```

The answer has the status 201 and the new ID, together with the Plant Snapshot and the Results Report. Both are left empty in this example. The `Location` header is the address of the summary.

```json
{
  "analysis_id": "3f1c0a9be27d4856a1d29c40e85b7f63",
  "snapshot": {},
  "report": {}
}
```

The report already has the figures, so a second request isn't needed. To read them again later, use the ID:

```sh
curl https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io/api/v1/analyses/3f1c0a9be27d4856a1d29c40e85b7f63/metrics/summary
```

Keep the ID. Analyses can't be listed, and anyone who has the ID can read them. An Analysis older than seven days is deleted when a new one is created.

## Limits for an upload

| Limit | Value |
| --- | --- |
| File size | 10 MB (10,485,760 bytes) |
| File types | `.csv` and `.json` |
| Errors in the file | 20,000 |
| Different pairs of Machine and Product | 10,000 |

The last two protect the API's memory, and can be changed in its [settings](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/Deployment-Guide#settings-of-the-api). The command line has none of the size limits.

## Errors

Every error has the same format:

```json
{
  "code": "analysis_not_found",
  "message": "There is no Analysis with the ID 'other'"
}
```

| Status | Code | Meaning |
| --- | --- | --- |
| 404 | `analysis_not_found` | There is no Analysis with that ID, or it was deleted |
| 404 | `machine_not_found`, `product_not_found` | The Analysis has no such Machine or Product |
| 404 | `not_found` | The API has no such address |
| 405 | `method_not_allowed` | The address exists, but not for that method |
| 413 | `content_too_large` | The file is larger than 10 MB |
| 415 | `unsupported_file_type` | The file is not CSV or JSON |
| 422 | `unusable_file` | The whole file can't be analyzed; the message says why |
| 422 | `too_many_errors`, `too_many_pairs` | The file is over one of the limits |
| 422 | `invalid_request` | A parameter is wrong, or no file was sent |
| 500 | `internal_server_error` | Something unexpected failed |
| 503 | `storage_unavailable` | The database can't be reached; `Retry-After` says when to try again |

The sample never needs the database, so it still works during a 503.
