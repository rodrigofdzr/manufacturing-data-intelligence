- **Online:** `https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io`
- **On your own computer:** `http://127.0.0.1:8000`, after starting it as the [README](https://github.com/rodrigofdzr/manufacturing-data-intelligence#use-the-api) explains
- **Interactive documentation:** `/docs`, where you can send requests

The online API stops when nobody uses it, so the first request can take longer.

## Endpoints

`{analysis_id}` is the ID of an uploaded Analysis, or `sample` for the built-in one.

They are in the same four sections as in the interactive documentation.

### Summary

| Method | Endpoint | What it does |
| --- | --- | --- |
| `GET` | `/api/v1/analyses` | The IDs of all Analyses, each with its metadata; `sample` comes first, then the newest |
| `POST` | `/api/v1/analyses` | Uploads a file and returns its ID, Plant Snapshot and Results Report |
| `GET` | `/api/v1/analyses/{analysis_id}` | The whole Results Report |
| `GET` | `/api/v1/summary/{analysis_id}` | A shorter version of the report: only its `metadata`, `metrics` and `parts` |
| `GET` | `/api/v1/metadata/{analysis_id}` | The source file's name, when it was analyzed and the version of the format |
| `GET` | `/api/v1/parts/{analysis_id}` | Total, Good and Defective Parts |

### Data quality

| Method | Endpoint | What it does |
| --- | --- | --- |
| `GET` | `/api/v1/audit/summary/{analysis_id}` | Valid and invalid records, errors by type and the Error Rate |
| `GET` | `/api/v1/audit/invalid-rows/{analysis_id}` | The Invalid Rows, in pages |

### Machines

| Method | Endpoint | What it does |
| --- | --- | --- |
| `GET` | `/api/v1/machines/{analysis_id}` | Every Machine, without its Products |
| `GET` | `/api/v1/machines/{analysis_id}/{machine_id}` | One Machine, with its Products |
| `GET` | `/api/v1/machines/{analysis_id}/{machine_id}/products` | Only the Products of that Machine |
| `GET` | `/api/v1/machines/{analysis_id}/{machine_id}/products/{product_id}` | One Product on that Machine |

### Products

| Method | Endpoint | What it does |
| --- | --- | --- |
| `GET` | `/api/v1/products/{analysis_id}` | Every Product, without its Machines |
| `GET` | `/api/v1/products/{analysis_id}/{product_id}` | One Product, with its Machines |
| `GET` | `/api/v1/products/{analysis_id}/{product_id}/machines` | Only the Machines that made that Product |

### About the API itself

| Method | Endpoint | What it does |
| --- | --- | --- |
| `GET` | `/health` | Whether the API is running |
| `GET` | `/docs` | The interactive documentation |
| `GET` | `/openapi.json` | The OpenAPI 3.1 specification, for tools such as Postman |

## Details

### IDs of Analyses

A new Analysis gets a random UUID (version 4), such as `3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63`. Any version of UUID is accepted, with or without dashes and in upper or lower case, so IDs from before this format still work.

Any other ID, except `sample`, is malformed. It returns a 422 with the code `invalid_request`. A UUID that belongs to no Analysis returns a 404.

`GET /api/v1/analyses` lists every Analysis under its ID. Without any uploads, only the sample is there:

```sh
curl http://127.0.0.1:8000/api/v1/analyses
```

```json
{
  "sample": {
    "schema_version": "1.0",
    "generated_at": "2026-12-28T05:53:40+00:00",
    "source_file": "sample_data.csv"
  }
}
```

The list needs the database, so it returns a 503 when the database can't be reached.

### Breakdowns by Machine and Product

Lists of Machines or Products are objects with the IDs as keys, not arrays. This is one Product on one Machine:

```sh
curl http://127.0.0.1:8000/api/v1/machines/sample/MC-001/products/PRD-001
```

```json
{
  "total_parts": 56,
  "good_parts": 51,
  "defective_parts": 5,
  "total_defects": 7,
  "share_percentage": 19.69
}
```

`share_percentage` is the share of the Machine's Good Parts. In the list of Machines that made a Product, it is the share of the Product's Good Parts. There is no Average Cycle Time here, because the Plant Snapshot only keeps cycle times by Machine.

A Machine that only had Downtime for a Product is still listed for it, with zero parts.

Machine and Product IDs come from the source file. Encode special characters in them: `Hall 1/Press` becomes `Hall%201%2FPress`.

A few IDs can't be read at every address, because the API can't tell a slash in an ID from one in the address:

| ID | Addresses that misread it |
| --- | --- |
| A Machine ID that contains `/products/` or ends with `/products` | The Machine, the list of its Products, and one Product on that Machine |
| A Product ID that ends with `/machines` | The Product |

For example, Machine `A/products/B` is read as Product `B` on Machine `A`. The answer is then usually a 404, but it can also be about another Machine or Product, if there is one with that ID. The records are still valid, and their figures are in the lists of all Machines and Products and in the whole Results Report.

### Pages of Invalid Rows

`/api/v1/audit/invalid-rows/{analysis_id}` accepts these parameters:

| Parameter | Meaning | Default |
| --- | --- | --- |
| `error_code` | Only rows with this type of error | All types |
| `limit` | The most rows to return, from 1 to 500 | 50 |
| `offset` | How many rows to skip | 0 |

```sh
curl "http://127.0.0.1:8000/api/v1/audit/invalid-rows/sample?error_code=duplicate_record"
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

The answer has the status 201 and the new ID, together with the Plant Snapshot and the Results Report. Both are left empty in this example. The `Location` header is the address of the whole Results Report.

```json
{
  "analysis_id": "3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63",
  "snapshot": {},
  "report": {}
}
```

The report already has the figures, so a second request isn't needed. To read them again later, use the ID in place of `sample`:

```sh
curl https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io/api/v1/analyses/sample
```

If you lose the ID, look it up in the list of all Analyses. Anyone can use that list and read the results, so don't upload confidential files. An Analysis older than seven days is deleted when a new one is created.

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
  "message": "There is no Analysis with the ID '3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63'"
}
```

| Status | Code | Meaning |
| --- | --- | --- |
| 404 | `analysis_not_found` | There is no Analysis with that ID, or it was deleted |
| 404 | `machine_not_found`, `product_not_found` | The Analysis has no such Machine or Product, or the Machine didn't make that Product |
| 404 | `not_found` | The API has no such address |
| 405 | `method_not_allowed` | The address exists, but not for that method |
| 413 | `content_too_large` | The file is larger than 10 MB |
| 415 | `unsupported_file_type` | The file is not CSV or JSON |
| 422 | `unusable_file` | The whole file can't be analyzed; the message says why |
| 422 | `too_many_errors`, `too_many_pairs` | The file is over one of the limits |
| 422 | `invalid_request` | The ID of the Analysis is malformed, a parameter is wrong, or no file was sent |
| 500 | `internal_server_error` | Something unexpected failed |
| 503 | `storage_unavailable` | The database can't be reached; `Retry-After` says when to try again |

The sample never needs the database, so it still works during a 503.
