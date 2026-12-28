# Validation and Saved Format

## The columns

Spaces around a value are removed first. Nothing else is corrected.

| Column | Accepted values |
| --- | --- |
| `Timestamp` | An ISO 8601 date and time, such as `2026-11-02 06:00:00` |
| `Machine ID`, `Product ID` | Any text that is not empty |
| `Cycle Time` | A number of at least 0 |
| `Production Status` | Exactly `Completed`, `Rejected` or `Downtime` |
| `Defect Count` | A whole number of at least 0 |
| `Temperature` | A number from 0 to 100 |

## Types of error

| Code | When it is used | Example |
| --- | --- | --- |
| `missing_value` | The value is empty or absent | No cycle time |
| `invalid_format` | The value can't be read as its type | `1.5` as a defect count |
| `out_of_range` | The number is outside the limits | A temperature of `145.0` |
| `unknown_value` | The status is not one of the three | `Paused` |
| `duplicate_record` | An earlier valid record has the same timestamp and Machine | The second of two equal records |

- Every field is checked, so one row can have several errors. It still counts as one Invalid Row.
- Each field reports only its first problem, in the order of the table.
- Duplicates are only looked for when all the fields are valid. The first record is kept.
- A row with more values than the header has columns is an `invalid_format`, because its values may have shifted.

The limits are in one place, `ValidationRules`, so they can be changed for another process.

## Unusable Files

Some problems affect the whole file: it is empty, it is not UTF-8 text, it is not valid JSON, or a column is missing or repeated. The analysis then stops with one clear error instead of reporting every row.

## The Plant Snapshot: `snapshot.json`

It has the exact counts, and every figure can be calculated from it. This is a shortened example:

```json
{
  "metadata": {
    "schema_version": "1.0",
    "generated_at": "2026-12-28T05:53:40+00:00",
    "source_file": "sample_data.csv"
  },
  "ingestion_audit": {
    "valid_records": 2482,
    "invalid_records": 18,
    "errors_by_code": {
      "missing_value": 9,
      "invalid_format": 2,
      "out_of_range": 6,
      "unknown_value": 0,
      "duplicate_record": 1
    }
  },
  "machines": {
    "MC-001": {
      "total_records": 309,
      "cycle_time_sum": 14937.849999999999,
      "cycle_time_count": 288,
      "outputs_by_product": {
        "PRD-001": {
          "total_parts": 56,
          "good_parts": 51,
          "defective_parts": 5,
          "total_defects": 7
        }
      }
    }
  },
  "invalid_rows": [
    {
      "row_number": 72,
      "errors": [
        {
          "field": "Cycle Time",
          "code": "missing_value",
          "raw_value": "",
          "message": "Must not be empty"
        }
      ]
    }
  ]
}
```

- `row_number` counts the records, starting at 1 and without the header.
- `raw_value` is the original value. For a duplicate, it has the timestamp and the Machine ID, and `field` is `null`.
- Machines and Products are in alphabetical order, so two snapshots are easy to compare.

## The Results Report: `results.json`

It has the figures for people, rounded to two decimals. The API's summary has the same format.

| Section | Contents |
| --- | --- |
| `metadata` | The same as in the snapshot |
| `metrics` | Total records, Average Cycle Time, Total Defects, Production Count by Machine and Error Rate |
| `parts` | Total, Good and Defective Parts |
| `data_quality` | Valid and invalid records, and errors by type |
| `machines` | The figures of each Machine, divided by Product |
| `products` | The figures of each Product, divided by Machine |

Each file is written to a temporary file first and then put in place in one step, so nobody can read a half-written one.
