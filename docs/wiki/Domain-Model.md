# Domain Model

The model follows Domain-Driven Design: the classes use the same words as the people who read the figures.

![Class diagram: a Plant Snapshot owns its metadata, its audit, its Machines and its Invalid Rows. Each Machine owns its Product Outputs.](images/domain-model.svg)

The hierarchy mirrors the factory. A `PlantSnapshot` holds Machines, and each `Machine` tracks a `ProductOutput` for every Product it makes. Every incoming row is checked against `ValidationRules`. A valid one becomes a `CycleEvent` and is counted by its Machine; the others are listed as Invalid Rows. The `IngestionAudit` counts both.

## How Domain-Driven Design is used

| Idea | In this project |
| --- | --- |
| One shared language | The [glossary](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/GLOSSARY.md) defines each word, and the code uses the same ones. |
| Value objects | `CycleEvent`, `InvalidRow`, `FieldError`, `ValidationRules` and `BatchMetadata` can't be changed after they are created. |
| Aggregate root | `Machine`. A `ProductOutput` belongs to one Machine and is only updated through it. |
| Rules inside the model | A `CycleEvent` knows if it made a Good Part or a Defective Part. A `Machine` adds up its own Products. |
| Repository | `SnapshotStore` saves and finds whole Plant Snapshots. |
| Independent domain | The core knows nothing about the API, the database or the web page. |

## The classes

| Class | What it is |
| --- | --- |
| `CycleEvent` | One valid record. It can't be changed, and it is dropped after it is counted. |
| `PlantSnapshot` | Everything that is saved about one source file. |
| `Machine` | The aggregate root for production: it holds the counts for each Product it makes. |
| `ProductOutput` | What one Machine made of one Product. |
| `IngestionAudit` | How many records were valid, and how many errors of each type there were. |
| `InvalidRow` | A record that was left out, with all its errors. |
| `FieldError` | One reason why a record can't be trusted. |
| `ValidationRules` | The limits that a record is checked against. They are not saved. |
| `BatchMetadata` | The source file's name, when it was analyzed and the version of the format. |

## Rules

| Production Status | Defects | Result |
| --- | --- | --- |
| Completed | 0 | Good Part |
| Completed | 1 or more | Defective Part |
| Rejected | Any number | Defective Part |
| Downtime | Any number | No part |

- Production Count is the number of Good Parts.
- Total Parts = Good Parts + Defective Parts.
- A Defective Part counts once, however many defects it has.
- Total Defects adds up the defects of every valid record.
- Average Cycle Time leaves out Downtime. It is saved as a sum and a count, because averaging the Machines' averages would give a wrong figure for the plant.

## Why Machines are the center

- **It matches the factory.** Every record comes from a Machine.
- **The counts stay small.** They take O(machines × products) space instead of O(rows). A file with ten times more rows from the same Machines and Products needs no more counts.
- **Machines and Products can't disagree.** Figures by Product are added up from each Machine's `outputs_by_product`, so both views come from the same numbers.

Two things still grow with the file: one small key per valid row, kept only while the file is read to find duplicates, and the list of Invalid Rows.

## Metrics

Each metric is one small function in [`metrics.py`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/src/manufacturing_data_intelligence/core/metrics.py). It takes a Plant Snapshot and returns a figure.

| Figure | How it is calculated |
| --- | --- |
| Total records | Valid records + Invalid Rows |
| Error Rate | Invalid Rows ÷ total records × 100 |
| Average Cycle Time | Sum of cycle times ÷ number of cycles, without Downtime |
| Total Defects | Sum of the defects of each Machine |
| Production Count by Machine | Sum of the Good Parts of each Machine |

Without any records, the Error Rate is 0 and the Average Cycle Time is empty (`null`), not 0.
