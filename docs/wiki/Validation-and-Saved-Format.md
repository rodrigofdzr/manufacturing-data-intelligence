The [README](https://github.com/rodrigofdzr/manufacturing-data-intelligence#analyze-a-file) lists the seven columns and their accepted values. This page explains what happens to the values that are not accepted.

## How a record is checked

```mermaid
flowchart TD
    row[Record] --> fields["Trim and check all 7 fields,<br/>and look for extra values"]
    fields --> errors{Any Field Error?}
    errors -- yes --> invalid[Invalid Row with every error]
    errors -- no --> seen{Same timestamp and Machine<br/>as an earlier valid record?}
    seen -- yes --> duplicate[Invalid Row: duplicate_record]
    seen -- no --> counted[Cycle Event, counted by its Machine]
```

## Types of error

| Code | When it is used | Example |
| --- | --- | --- |
| `missing_value` | The value is empty or absent | No cycle time |
| `invalid_format` | The value can't be read as its type, or the row has more values than the header | `1.5` as a defect count |
| `out_of_range` | The number is outside the limits | A temperature of `145.0` |
| `unknown_value` | The status is not one of the three | `Paused` |
| `duplicate_record` | An earlier valid record has the same timestamp and Machine | The second of two equal records |

- Every field is checked, so one row can have several errors. It still counts as one Invalid Row.
- Each field reports only its first problem, in the order of the table.
- Spaces around a value are removed first. Nothing else is corrected.

The limits are in one place, `ValidationRules` in [`validation.py`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/src/manufacturing_data_intelligence/core/validation.py). Changing them means changing the code.

## Edge cases

### Values

| Value | Result |
| --- | --- |
| Status `completed` | `unknown_value`: capitals matter |
| Timestamp `2026-11-02`, without a time | `invalid_format` |
| Cycle time `0`, or temperature `0` or `100` | Valid: the limits are included |
| Cycle time `nan` or `1_000` | `invalid_format`, although Python itself would accept both |
| Cycle time or defect count above 9,007,199,254,740,991 | `out_of_range`: larger whole numbers are not exact in every JSON reader |

### Rows

| Row | Result |
| --- | --- |
| Too few values | `missing_value` for each required column without one |
| `42,16` as a temperature, with a decimal comma | `invalid_format` for the row: it becomes a believable 42 and a leftover 16 |
| Extra commas at the end, with nothing after them | Valid: empty leftovers are ignored |
| A blank line in a CSV file | Skipped. It is not a record and has no row number |

### Duplicates

| Case | Result |
| --- | --- |
| `2026-11-02 06:00:00` and `2026-11-02T06:00:00`, same Machine | The second is a Duplicate Record: the times are compared, not the text |
| Same timestamp and Machine, but another Product | Still a Duplicate Record |
| The first record is invalid and the second is valid | The second is counted: only valid records are remembered |
| The second record is a repeat and also has a wrong value | Only the wrong value is reported |

### Worked example

This row has five errors:

```text
bad,M1,P1,-5,completed,1.5,145
```

| Column | Value | Code | Message |
| --- | --- | --- | --- |
| `Timestamp` | `bad` | `invalid_format` | Must be an ISO 8601 date and time |
| `Cycle Time` | `-5` | `out_of_range` | Must be >= 0 |
| `Production Status` | `completed` | `unknown_value` | Must be one of: Completed, Rejected, Downtime |
| `Defect Count` | `1.5` | `invalid_format` | Must be a whole number |
| `Temperature` | `145` | `out_of_range` | Must be <= 100 |

It adds five to the errors by type, but only one to the Invalid Rows.

## Unusable Files

Some problems affect the whole file. The analysis then stops with one clear error instead of reporting every row.

| Problem | Message |
| --- | --- |
| Empty file | The file is empty. |
| Not UTF-8 text | The file is not UTF-8 text. |
| A column is missing | Missing required columns: Cycle Time, Temperature. |
| A required column appears twice | Columns that appear more than once: Timestamp. |
| A quote in a CSV file is never closed | The file is not valid CSV from line 2. Check for a missing quote. |
| Invalid JSON | The file is not valid JSON (line 1, column 3). |
| JSON that is not an array of objects | The file must be a JSON array of record objects. |

- A file with a header but no records is not an Unusable File. It gives 0 records and an Error Rate of 0.
- In JSON, a column is only missing if no record has it. If just some records lack it, those are Invalid Rows with `missing_value`.
- A file that doesn't end in `.csv` or `.json` is refused before it is read.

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

- `row_number` counts the records, starting at 1, without the header or blank lines.
- `raw_value` is the original value. For a duplicate, it has the timestamp and the Machine ID, and `field` is `null`.
- Machines and Products are in alphabetical order, so two snapshots are easy to compare.

## The Results Report: `results.json`

It has the figures for people, rounded to two decimals. The API returns the same format at `/api/v1/analyses/{analysis_id}`. `/api/v1/summary/{analysis_id}` is a shorter version, with only the first three sections.

| Section | Contents |
| --- | --- |
| `metadata` | The same as in the snapshot |
| `metrics` | Total records, Average Cycle Time, Total Defects, Production Count by Machine and Error Rate |
| `parts` | Total, Good and Defective Parts |
| `data_quality` | Valid and invalid records, and errors by type |
| `machines` | The figures of each Machine, divided by Product |
| `products` | The figures of each Product, divided by Machine |

Each file is written to a temporary file first and then put in place in one step, so nobody can read a half-written one.
